from __future__ import annotations

import shutil
import time
import warnings
from dataclasses import asdict
from datetime import UTC, date, datetime
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar

import geojson
import sentry_sdk.logger
from airnet.models.base.route import Route
from airnet.models.base.waypoint import Waypoint
from airnet.networks.bas_air_unit_main import (
    BasAirUnitMainNetwork,
)
from geojson import FeatureCollection, Point
from lantern.contrib.non_interactive_publishing_workflow import (
    Args as NonInteractiveWorkflowArgs,
)
from lantern.contrib.non_interactive_publishing_workflow import (
    entrypoint as non_interactive_workflow,
)
from lantern.lib.magic_distribution.formats import (
    ArtefactFormatLabel,
    ArtefactFormatNotSupportedError,
    ArtefactFormatUnknownError,
)
from lantern.lib.magic_distribution.models.artefact import ArtefactLocalFile
from lantern.lib.magic_distribution.sharepoint.client import (
    MagicResourceDistributionClient,
    SharePointClient,
)
from lantern.lib.magic_distribution.sharepoint.utils import get_sharepoint_permissions
from lantern.lib.metadata_library.models.record.elements.common import Date
from lantern.lib.metadata_library.models.record.elements.distribution import (
    Distributions,
)
from lantern.lib.metadata_library.models.record.elements.identification import Extent
from lantern.lib.metadata_library.models.record.presets.extents import make_bbox_extent
from lantern.lib.metadata_library.models.record.record import Record as BaseRecord
from lantern.lib.metadata_library.models.record.utils.admin import (
    AdministrationKeys,
    get_admin,
)
from lantern.models.record.revision import RecordRevision
from requests import HTTPError

if TYPE_CHECKING:
    import logging
    from collections.abc import Sequence
    from pathlib import Path, PurePath

    from lantern.catalogues.bas import BasCatalogue
    from lantern.lib.magic_distribution.arcgis.client import ArcGisClient
    from lantern.lib.magic_distribution.arcgis.gis.dataclasses import Item as ArcGisItem
    from lantern.lib.magic_distribution.sharepoint.models.artefact import (
        ArtefactSharePointFile,
    )

    from airnet_automation.config import Config

GEOM_PRECISION = 3


def _sentry_log_record(record: RecordRevision | AirNetRecord, msg: str) -> None:
    """Pass details of a record useful for debugging to Sentry."""
    _file_revision = record.file_revision if isinstance(record, RecordRevision) else "N/A"
    _revision = record.identification.dates.revision.date.isoformat() if record.identification.dates.revision else None
    sentry_sdk.logger.info(
        msg,
        attributes={
            "record.file_identifier": record.file_identifier,
            "record.file_revision": _file_revision,
            "record.sha1": record.sha1,
            "record.date_stamp": record.metadata.date_stamp.isoformat(),
            "record.revision_date": _revision,
            "record.edition": record.identification.edition,
            "record.citation": record.identification.other_citation_details,
            "record.dist_opts_count": len(record.distribution),
        },
    )


class SnapshotsClient(SharePointClient):
    """
    Simple SharePoint client for versioning files.

    Leverages SharePoint's native versioning feature to maintain a history of changes made to uploaded files.
    """

    def __init__(
        self,
        logger: logging.Logger,
        tenant_id: str,
        app_client_id: str,
        app_client_secret: str,
        site_id: str,
        library_name: str,
        base_path: PurePath,
    ) -> None:
        super().__init__(logger, tenant_id, app_client_id, app_client_secret, site_id, library_name)
        self._base_path = base_path

    def snapshot(self, file: Path) -> None:
        """
        Upload file, overwriting an existing file to capture a new version, or to start a new a file history.

        Files are uploaded to `base_path` as a flat structure. Ensure files have stable names, unique across files.
        """
        self._ensure_folder_path(self._base_path)
        self._upload_file_path(file=file, path=self._base_path)


class AirNetRecord(BaseRecord):
    """
    Application metadata record.

    Updates selected properties within an existing source record.
    """

    @staticmethod
    def _updated_date(arcgis: ArcGisClient, item: ArcGisItem) -> datetime:
        """Get resource last update date based on a source ArcGIS layer."""
        endpoint = arcgis.get_service_endpoint_for_item(item)
        if not endpoint:
            msg = "Invalid item."
            raise RuntimeError(msg)
        return arcgis.get_fs_layer_last_data_update(service_endpoint=endpoint)

    @staticmethod
    def _edition(previous: str, update_date: datetime) -> str:
        """
        Determine edition based on data update date.

        Where the edition is in the form '{date}.{iteration within date}', i.e. '2014-06-30.2' where one earlier iteration
        has already been created for 2014-06-30. Iteration count resets at midnight each day.
        """
        date_: date = date.fromisoformat(previous.split(".", maxsplit=1)[0])
        if date_ == update_date.date():
            return f"{date_.isoformat()}.{int(previous.split('.')[1]) + 1}"
        return f"{update_date.date().isoformat()}.1"

    @staticmethod
    def _citation(previous: str, previous_edition: str, edition: str) -> str:
        """Update version based on edition embedded within citation."""
        return previous.replace(f"(Version {previous_edition})", f"(Version {edition})")

    @staticmethod
    def _extent(arcgis: ArcGisClient, item: ArcGisItem) -> Extent:
        bbox = arcgis.get_item_geo_extent(item)
        if not bbox:
            msg = "Could not get bounding extent from layer."
            raise ValueError(msg) from None
        return Extent(
            identifier="bounding",
            geographic=make_bbox_extent(min_x=bbox.x_min, max_x=bbox.x_max, min_y=bbox.y_min, max_y=bbox.y_max),
        )

    @staticmethod
    def _post_init(
        logger: logging.Logger,
        arcgis: ArcGisClient,
        waypoints_item_id: str,
        distribution: Distributions,
        source_record: BaseRecord,
    ) -> dict:
        """
        Load and update source record with information derived from source layer.

        Waypoint layer used as routes are built from waypoints so cover the same extent and revision date.

        Returns dict suitable for constructing a new AirNetRecord instance.
        """
        waypoints_item = arcgis.get_item(waypoints_item_id)
        updated = AirNetRecord._updated_date(arcgis=arcgis, item=waypoints_item)
        record = BaseRecord.loads(source_record.dumps(strip_admin=False))

        if not record.identification.dates.revision:
            record.identification.dates.revision = Date(date=updated)
        record.identification.dates.revision.date = updated
        record.identification.edition = AirNetRecord._edition(
            previous=source_record.identification.edition or str(0), update_date=updated
        )
        record.identification.other_citation_details = AirNetRecord._citation(
            previous=source_record.identification.other_citation_details or "",
            previous_edition=source_record.identification.edition or str(0),
            edition=record.identification.edition or str(1),
        )
        record.identification.extents.set(AirNetRecord._extent(arcgis=arcgis, item=waypoints_item))
        record.distribution = distribution

        logger.info("Record edition: %s", record.identification.edition)
        if record != source_record:
            logger.info("Record is different to source.")
            record.metadata.date_stamp = datetime.now(tz=UTC).date()

        record.validate()
        logger.info("Record validates")

        return record.dumps(strip_admin=False)

    @classmethod
    def loads(
        cls,
        logger: logging.Logger,
        arcgis: ArcGisClient,
        source_record: BaseRecord,
        waypoints_item_id: str,
        distribution: Distributions,
    ) -> AirNetRecord:  # ty: ignore[incompatible-method-override]
        """Create a Record from a JSON schema instance."""
        config = cls._post_init(
            logger=logger,
            arcgis=arcgis,
            waypoints_item_id=waypoints_item_id,
            distribution=distribution,
            source_record=source_record,
        )
        return cls.structure(config)  # type: ignore[bad-return]  # ty: ignore[invalid-explicit-return]

    def dump_json(self, record_path: Path) -> None:
        """Write out JSON encoded record."""
        with record_path.open(mode="w") as f:
            f.write(self.dumps_json(strip_admin=False))

    def publish(self, record_path: Path, branch: str, webhook: str, logs_url: str) -> None:
        """Publish dumped record via the non-interactive publishing workflow."""
        record_path.parent.mkdir(parents=True, exist_ok=True)
        self.dump_json(record_path)

        args = NonInteractiveWorkflowArgs(
            env="live",
            path=record_path.parent,
            changeset_base=branch,
            changeset_title="Updating Air Unit travel network record",
            changeset_message="Routine updates for Assets Tracking Service records.\n\nPoint of contact: @felnne, @eleeld.",
            commit_title="Air Unit travel network update",
            commit_message="Automated update based on change to source layers.",
            author_name="Operations GIS",
            author_email="magicdev@bas.ac.uk",
            webhook=webhook,
            logs_url=logs_url,
            use_cache=False,
        )

        outputs = non_interactive_workflow(args)
        args_labelled = {f"pubcat.{k}": v for k, v in asdict(outputs).items()}
        sentry_sdk.logger.info("Published catalogue record", attributes=args_labelled)


class Outputs:
    """
    Application outputs.

    Generated outputs from source layers via AirNet library.
    """

    _snapshot_prefix: ClassVar[str] = "SNAPSHOT_"

    def __init__(
        self,
        logger: logging.Logger,
        arcgis: ArcGisClient,
        deposit_client: MagicResourceDistributionClient,
        snapshot_client: SnapshotsClient,
        admin_keys: AdministrationKeys,
        deposit_groups_mapping: dict[str, list[str]],
        outputs_path: Path,
        snapshots_path: Path,
        source_record: RecordRevision,
        waypoints_item_id: str,
        routes_item_id: str,
    ) -> None:
        self._logger = logger
        self._arcgis = arcgis
        self._deposit_client = deposit_client
        self._snapshot_client = snapshot_client
        self._admin_keys = admin_keys
        self._outputs_path = outputs_path
        self._snapshots_path = snapshots_path
        self._source_record = source_record
        self._waypoints_layer_id = waypoints_item_id
        self._routes_layer_id = routes_item_id

        self._deposit_groups_mapping = deposit_groups_mapping
        self._files_deposited: list[ArtefactSharePointFile] = []
        self._file_context: dict[str, tuple[str, str]] = {}
        self._network_waypoint_features: FeatureCollection = FeatureCollection([])
        self._network_route_features: FeatureCollection = FeatureCollection([])

    def _get_item_service(self, item: ArcGisItem) -> str:
        """Get service endpoint for an ArcGIS item."""
        endpoint = self._arcgis.get_service_endpoint_for_item(item)
        if not endpoint:
            raise RuntimeError()
        return endpoint

    def _get_features(self, item_id: str) -> tuple[ArcGisItem, FeatureCollection]:
        """Get features from an ArcGIS feature layer with a standardised coordinate precision."""
        item = self._arcgis.get_item(item_id)
        endpoint = self._get_item_service(item)
        return item, self._arcgis.fetch_fs_layer_features_geojson(endpoint, precision=GEOM_PRECISION)

    def _parse_waypoints(self, fc: FeatureCollection) -> list[Waypoint]:
        """
        Parse feature collection representing waypoints into base Waypoint model instances.

        Normalises geometry values for consistent matching against route vertexes.
        """
        self._logger.info("Parsing waypoints ...")
        waypoints = []

        for feat in fc.features:
            self._logger.info("Processing waypoint feature: %s", feat.id)

            if feat.properties.get("id") == "SPOLE":
                # workaround Arc not returning a geometry near the pole
                feat.geometry = Point(
                    coordinates=(-150.79566666666668, -89.96566666666666),
                    validate=True,
                    precision=GEOM_PRECISION,
                )
            if feat.geometry is None or feat.geometry.coordinates is None:
                self._logger.error("Feature %s has no coordinates, skipping", feat.id)
                continue
            if feat.properties.get("id") is not None:
                feat.properties["identifier"] = feat.properties["id"]
            if feat.properties.get("last_accessed_at") is not None:
                feat.properties["last_accessed_at"] = (
                    datetime.fromtimestamp(
                        timestamp=int(feat.properties["last_accessed_at"]) / 1000,
                        tz=UTC,
                    )
                    .date()
                    .isoformat()
                )

            try:
                waypoints.append(Waypoint.loads_feature(feat))
            except ValueError as e:
                self._logger.warning(
                    "Cannot load feature '%s' [%s]",
                    feat.properties.get("identifier"),
                    feat.id,
                    exc_info=e,
                )
        return waypoints

    def _parse_routes(self, fc: FeatureCollection, waypoints: list[Waypoint]) -> list[Route]:
        """Parse feature collection representing routes into base Route model instances."""
        self._logger.info("Parsing routes ...")
        routes = []

        for feat in fc.features:
            self._logger.info("Processing route feature: %s", feat.id)

            if feat.properties.get("id") is not None:
                feat.properties["identifier"] = feat.properties["id"]

            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", UserWarning)
                try:
                    routes.append(Route.loads_feature(feat, reference_waypoints=waypoints))
                except ValueError as e:
                    self._logger.warning(
                        "Cannot load route '%s' [%s]",
                        feat.properties.get("identifier"),
                        feat.id,
                        exc_info=e,
                    )
                except KeyError as e:
                    self._logger.warning(
                        "Cannot load route '%s', one or more unknown waypoints",
                        feat.properties.get("identifier"),
                        exc_info=e,
                    )
            for warning in caught:
                if issubclass(warning.category, UserWarning):
                    self._logger.info("Route [%s]: %s", feat.id, warning.message)
                else:
                    warnings.showwarning(
                        warning.message,
                        warning.category,
                        warning.filename,
                        warning.lineno,
                    )
        return routes

    def _get_layer_last_update(self, item: ArcGisItem) -> date:
        """Get last data update date for an ArcGIS item."""
        endpoint = self._get_item_service(item)
        return self._arcgis.get_fs_layer_last_data_update(endpoint).date()

    def _load_network(self) -> BasAirUnitMainNetwork:
        """Load network from source layers."""
        self._logger.info("Fetching waypoint features ...")
        waypoint_item, waypoint_features = self._get_features(self._waypoints_layer_id)
        self._network_waypoint_features: FeatureCollection = waypoint_features
        waypoints = self._parse_waypoints(fc=waypoint_features)

        self._logger.info("Fetching route features ...")
        _route_item, route_features = self._get_features(self._routes_layer_id)
        self._network_route_features: FeatureCollection = route_features
        routes = self._parse_routes(fc=route_features, waypoints=waypoints)

        self._logger.info("Fetching when waypoint features where last updated ...")
        last_update = self._get_layer_last_update(waypoint_item)

        network = BasAirUnitMainNetwork(
            logger=self._logger,
            update_at=last_update,
            output_path=self._outputs_path,
            waypoints=waypoints,
            routes=routes,
        )
        self._logger.info("Loaded network: %s", network)
        return network

    def _get_deposit_artefacts(self, resource_id: str) -> list[ArtefactLocalFile]:
        """Generate artefacts for supported file types."""
        self._logger.info(
            "Searching for artefacts WITH recursion in: %s",
            self._outputs_path.resolve(),
        )
        artefacts = []

        for path in self._outputs_path.glob("**/*.*"):
            if path.is_file():
                self._logger.info("Evaluating file: %s", path.resolve())
                artefact = ArtefactLocalFile(resource_id=resource_id, artefact_path=path)
                try:
                    artefact.validate_format()
                except (
                    ArtefactFormatUnknownError,
                    ArtefactFormatNotSupportedError,
                ) as e:
                    self._logger.exception("File artefact does not validate, skipping.", exc_info=e)
                    continue
                artefacts.append(artefact)
                self._logger.debug(artefact)

        return artefacts

    def _get_source_layer_dist_options(
        self, source_record: RecordRevision, waypoints_item_id: str, routes_item_id: str
    ) -> Distributions:
        """
        Generate service artefacts for source layers.

        Override transfer option title and description to contextualise each source.

        Only the item / feature layer distribution options are modified as feature service options are merged with each
        layer and not shown by the catalogue.
        """
        dist_options = Distributions([])
        for item_id in [waypoints_item_id, routes_item_id]:
            _label = "waypoints" if item_id == waypoints_item_id else "routes"
            _title = f"{_label.capitalize()} ArcGIS Feature Layer"
            _description = f"Access authoritative {_label} as an ArcGIS feature layer"

            _dist_opts = self._arcgis.get_artefact(
                item_ref=item_id, resource_id=source_record.file_identifier
            ).distribution_options
            _dist_opts[0].transfer_option.online_resource.title = _title
            _dist_opts[0].transfer_option.online_resource.description = _description
            dist_options.extend(_dist_opts)
        return dist_options

    def _snapshot_fc(self, fc: FeatureCollection, name: str) -> None:
        """Snapshot a feature collection."""
        snap_name = f"{self._snapshot_prefix}{name}.geojson"
        self._logger.info("Snapshotting '%s'", snap_name)
        snap_path = self._snapshots_path / snap_name
        with snap_path.open(mode="w") as f:
            geojson.dump(fc, f, indent=2)
        self._snapshot_client.snapshot(snap_path)

    def _snapshot_artefacts(self, network: BasAirUnitMainNetwork) -> None:
        """
        Snapshot outputs with stable file names.

        Uses intentionally stable file names with a snapshot prefix to work with SharePoint versioning
        (e.g. '00_NETWORK_2024_06_30.gpx' becomes 'SNAPSHOT_00_NETWORK.gpx').
        """
        date_str = f"_{network.revision_date_fmt}"

        for path in self._outputs_path.glob("**/*.*"):
            # use file name without date prefix
            snap_path = self._snapshots_path / f"{self._snapshot_prefix}{path.name.replace(date_str, '')}"
            shutil.copy2(path, snap_path)
            self._logger.info("Snapshotting '%s' as '%s'", path.name, snap_path.name)
            self._snapshot_client.snapshot(snap_path)

    def _clean_artefacts(self, artefacts: Sequence[ArtefactSharePointFile]) -> None:
        """Remove previously deposited outputs."""
        for artefact in artefacts:
            self._deposit_client.remove_artefact(artefact)

    @cached_property
    def network(self) -> BasAirUnitMainNetwork:
        """
        Constructed network.

        Cached to prevent repeated lookups against AGOL source layers.
        """
        return self._load_network()

    def generate(self) -> None:
        """Generate travel network outputs using Air Unit network utility."""
        network = self.network
        sentry_sdk.logger.info(
            "Network generated\n" + network.summary,
            attributes={
                "network.summary": repr(network),
                "network.waypoints.count": len(network._waypoints),
                "network.routes.count": len(network._routes),
            },
        )
        network.log_summary()

        network.dump_waypoints_csv()
        network.dump_waypoints_fpl()
        network.dump_routes_fpl()
        network.dump_network_gpx()
        network.dump_waypoints_report_pdf()
        self._file_context = network.distribution_context

        self._logger.info("Outputs generated to %s", self._outputs_path.resolve())
        sentry_sdk.logger.info(
            "Network outputs generated",
            attributes={"network.output_names": [p.name for p in self._outputs_path.glob("**/*.*")]},
        )
        network.log_distribution_context()

    def snapshot(self) -> None:
        """Capture snapshots of the source network and generated outputs."""
        self._snapshots_path.mkdir(parents=True, exist_ok=True)
        self._snapshot_artefacts(network=self.network)
        for fc, name in [
            (self._network_waypoint_features, "RAW_WAYPOINTS"),
            (self._network_route_features, "RAW_ROUTES"),
        ]:
            self._snapshot_fc(fc=fc, name=name)

        _snapshot_paths = list(self._snapshots_path.glob("**/*.*"))
        sentry_sdk.logger.info(
            "Network and outputs snapshotted",
            attributes={
                "snapshots.count": len(_snapshot_paths),
                "snapshots.names": [p.name for p in _snapshot_paths],
            },
        )

    def deposit(self) -> None:
        """
        Deposits outputs in the MAGIC Resource Distribution service.

        A source record is used for associating artefacts to a resource and determining their access permissions.
        """
        resource_id = self._source_record.file_identifier
        if not resource_id:
            msg = "Invalid source record."
            raise RuntimeError(msg)

        admin_meta = get_admin(keys=self._admin_keys, record=self._source_record)
        access_groups, unrestricted = get_sharepoint_permissions(
            admin_meta=admin_meta, groups_mapping=self._deposit_groups_mapping
        )

        existing = self._deposit_client.get_resource_artefacts(resource_id)
        artefacts = self._get_deposit_artefacts(resource_id)
        unchanged: list[ArtefactSharePointFile] = []
        new: list[ArtefactSharePointFile] = []

        for artefact in artefacts:
            self._logger.info("Depositing %s ...", repr(artefact))
            try:
                deposit, is_new = self._deposit_client.deposit_artefact(
                    artefact=artefact,
                    access_groups=access_groups,
                    unrestricted=unrestricted,
                )
            except HTTPError as e:
                self._logger.exception("Error depositing artefact, skipping", exc_info=e)
                if e.response:
                    self._logger.info(e.response.content)
                continue
            else:
                if is_new:
                    new.append(deposit)
                    continue
                unchanged.append(deposit)

        # remove previous artefacts that aren't in current set or snapshots
        deposited = new + unchanged
        outdated = [a for a in existing if a not in deposited or a.name.startswith(self._snapshot_prefix)]
        self._clean_artefacts(outdated)

        self._files_deposited = deposited

        sentry_sdk.logger.info(
            "Outputs deposited",
            attributes={
                "deposits.existing_count": len(existing),
                "deposits.outdated_count": len(outdated),
                "deposits.outdated_names": [a.name for a in outdated],
                "deposits.unchanged_count": len(unchanged),
                "deposits.unchanged_names": [a.name for a in unchanged],
                "deposits.unchanged_ids": [a.artefact_id for a in unchanged],
                "deposits.new_count": len(new),
                "deposits.new_names": [a.name for a in new],
                "deposits.new_ids": [a.artefact_id for a in new],
            },
        )

    @property
    def distributions(self) -> Distributions:
        """Construct distribution options for generated outputs and source layers, in specific order."""
        _services = self._get_source_layer_dist_options(
            source_record=self._source_record,
            waypoints_item_id=self._waypoints_layer_id,
            routes_item_id=self._routes_layer_id,
        )

        _pdf = []
        _gpx = []
        _csv = []
        _fpl = []
        for artefact in self._files_deposited:
            if artefact.name.startswith(self._snapshot_prefix):
                # ignore snapshots
                continue

            self._logger.info("Creating distribution option for %s ...", repr(artefact))
            dist_opt = artefact.distribution_option
            if artefact.name in self._file_context:
                title, description = self._file_context[artefact.name]
                dist_opt.transfer_option.online_resource.title = title
                dist_opt.transfer_option.online_resource.description = description

            if artefact.format_label == ArtefactFormatLabel.PDF:
                _pdf.append(dist_opt)
                continue
            if artefact.format_label == ArtefactFormatLabel.GPX:
                _gpx.append(dist_opt)
                continue
            if artefact.format_label == ArtefactFormatLabel.CSV:
                _csv.append(dist_opt)
                continue
            if artefact.format_label == ArtefactFormatLabel.FPL:
                _fpl.append(dist_opt)
                continue

        # sort FPL files by waypoints file, then routes (ordered by name and the flight plan ID these contain)
        _fpl.sort(
            key=lambda f: (
                f.transfer_option.online_resource.title != "Waypoints FPL",
                f.transfer_option.online_resource.title,
            )
        )
        distributions = Distributions([*_pdf, *_gpx, *_csv, *_fpl, *_services])
        self._logger.info(
            "Generated %s distribution options from %s artefacts.",
            len(distributions),
            len(_services + self._files_deposited),
        )
        return distributions


def run(
    logger: logging.Logger,
    config: Config,
    catalogue: BasCatalogue,
    arc_client: ArcGisClient,
    deposit_client: MagicResourceDistributionClient,
    snapshot_client: SnapshotsClient,
    base_path: Path,
) -> None:
    """Workflow."""
    _label = "Air Unit travel network outputs workflow"
    _start = time.monotonic()

    logger.info("Starting %s", _label)
    sentry_sdk.logger.info(
        "Workflow starting",
        attributes={"workflow.name": _label},
    )

    logger.info("Getting Source catalogue record")
    source_record = catalogue.repo.select_record(
        file_identifier=config.DATA_TARGET_METADATA_RECORD_ID, branch=config.DATA_TARGET_METADATA_BRANCH, cached=False
    )
    _sentry_log_record(record=source_record, msg="Fetched source catalogue record")

    outputs = Outputs(
        logger=logger,
        arcgis=arc_client,
        deposit_client=deposit_client,
        snapshot_client=snapshot_client,
        admin_keys=config.ADMIN_METADATA_KEYS,
        deposit_groups_mapping=config.FILE_DEPOSIT_GROUPS_MAPPING,
        outputs_path=base_path.joinpath("outputs"),
        snapshots_path=base_path.joinpath("snapshots"),
        source_record=source_record,
        waypoints_item_id=config.DATA_SRC_LAYER_WAYPOINTS_ID,
        routes_item_id=config.DATA_SRC_LAYER_ROUTES_ID,
    )
    logger.info("Generating outputs as file artefacts ...")
    outputs.generate()
    logger.info("Outputs generated")

    logger.info("Snapshotting network and file artefacts ...")
    outputs.snapshot()
    logger.info("Network and outputs snapshotted")

    logger.info("Depositing artefacts ...")
    outputs.deposit()
    logger.info("Artefacts deposited")

    logger.info("Generating revised record from source...")
    record = AirNetRecord.loads(
        logger=logger,
        arcgis=arc_client,
        source_record=source_record,
        waypoints_item_id=config.DATA_SRC_LAYER_WAYPOINTS_ID,
        distribution=outputs.distributions,
    )
    logger.info("Record generated")
    _sentry_log_record(record, "Generated catalogue record")

    logger.info("Publishing revised record...")
    record.publish(
        record_path=base_path.joinpath("records/record.json"),
        branch=config.DATA_TARGET_METADATA_BRANCH,
        webhook=config.DATA_WEBHOOK,
        logs_url=config.DATA_LOGS_URL,
    )
    logger.info("Record published")

    _duration = round(time.monotonic() - _start)
    logger.info("%s took %s seconds", _label, _duration)
    sentry_sdk.logger.info(
        "Workflow complete",
        attributes={
            "workflow.name": _label,
            "workflow.duration_ms": _duration,
            "workflow.records": [config.DATA_TARGET_METADATA_RECORD_ID],
        },
    )
