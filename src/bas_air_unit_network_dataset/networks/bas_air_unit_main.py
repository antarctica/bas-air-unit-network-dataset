from __future__ import annotations

from csv import DictWriter
from typing import TYPE_CHECKING

from gpxpy.gpx import GPX

from bas_air_unit_network_dataset.exporters.fpl.fpl import Fpl
from bas_air_unit_network_dataset.exporters.html.html import WaypointsReport
from bas_air_unit_network_dataset.exporters.pdf.pdf import PdfReport
from bas_air_unit_network_dataset.models.base.network import Network
from bas_air_unit_network_dataset.models.formats.csv import Waypoint as CsvWaypoint
from bas_air_unit_network_dataset.models.formats.fpl import Route as FplRoute
from bas_air_unit_network_dataset.models.formats.fpl import Waypoint as FplWaypoint
from bas_air_unit_network_dataset.models.formats.gpx import Route as GpxRoute
from bas_air_unit_network_dataset.models.formats.gpx import Waypoint as GpxWaypoint
from bas_air_unit_network_dataset.models.formats.html import WaypointsReportWaypoint

if TYPE_CHECKING:
    import logging
    from datetime import date
    from pathlib import Path

    from bas_air_unit_network_dataset.models.base.route import Route
    from bas_air_unit_network_dataset.models.base.waypoint import Waypoint


class BasAirUnitMainNetwork(Network):
    """
    BAS Air Unit main travel network.

    Extends Network class to use BAS Air Unit naming conventions and create outputs.

    The `updated_at` argument should represent when source data was last updated, not the current time.
    """

    def __init__(
        self, logger: logging.Logger, update_at: date, output_path: Path, waypoints: list[Waypoint], routes: list[Route]
    ) -> None:
        """
        Initialise network.

        Formatted revision date is intentionally made public for use in creating non-dated copies of outputs as
        snapshots (i.e. `snapshot_name = output_name.replace(network.revision_date_fmt, '')`.
        """
        super().__init__(waypoints=waypoints, routes=routes)
        self._logger = logger
        self.output_path = output_path
        self._revision_date = update_at
        self.revision_date_fmt = self._revision_date.strftime("%Y_%m_%d")

        self._csv_ddm_name = f"00_WAYPOINTS_DDM_{self.revision_date_fmt}.csv"
        self._csv_dd_name = f"00_WAYPOINTS_DD_{self.revision_date_fmt}.csv"
        self._gpx_name = f"00_NETWORK_{self.revision_date_fmt}.gpx"
        self._fpl_waypoints_name = f"00_WAYPOINTS_{self.revision_date_fmt}.fpl"
        self._pdf_name = f"00_WAYPOINTS_{self.revision_date_fmt}.pdf"

    @property
    def _fpl_routes(self) -> list[FplRoute]:
        """FPL encoded routes."""
        return [FplRoute.loads(route=r) for r in self._routes]

    @property
    def _routes_fpl_distribution_context(self) -> dict[str, tuple[str, str]]:
        """Return distribution context for variable FPL encoded routes, for use in metadata records."""
        return {r.file_name: (r.distribution_title, r.distribution_description) for r in self._fpl_routes}

    @property
    def _non_route_fpl_distribution_context(self) -> dict[str, tuple[str, str]]:
        """Return distribution context for predictable/known outputs, for use in metadata records."""
        return {
            self._csv_ddm_name: (
                "Waypoints CSV (DDM notation)",
                "Waypoints CSV spreadsheet with coordinates in degrees decimal minutes (DDM) notation.",
            ),
            self._csv_dd_name: (
                "Waypoints CSV (DD notation)",
                "Waypoints CSV spreadsheet with coordinates in decimal degrees (DD) notation.",
            ),
            self._gpx_name: (
                "Network GPX",
                "Full routes and waypoints network GPX file for use in handheld GPS units.",
            ),
            self._fpl_waypoints_name: (
                "Waypoints FPL",
                "Waypoints FPL file for use in Garmin aircraft GPS units.",
            ),
            self._pdf_name: (
                "Waypoints PDF",
                "Waypoints as a formatted PDF file for printing.",
            ),
        }

    @property
    def distribution_context(self) -> dict[str, tuple[str, str]]:
        """
        Return titles and descriptions for outputs, for use in metadata record distribution options.

        Returns a dict where keys are file names output by `dump_*()` methods and values are a tuple of
        (title, description) values.
        """
        return {**self._non_route_fpl_distribution_context, **self._routes_fpl_distribution_context}

    def dump_waypoints_csv(self) -> None:
        """
        Write network waypoints as CSV files for further processing and/or visualisation.

        Waypoints are written using decimal degrees (DD) to suit BAS Field Operations and decimal degrees minutes (DDM)
        to suit the BAS Air Unit. Column order based on Air Unit feedback [MAGIC/air-unit-network-dataset#133].

        Explicit newline parameter needed to avoid extra blank lines in files on Windows [#63].

        Files are named according to Air Unit conventions.
        """
        base_path = self.output_path.joinpath("CSV")
        base_path.mkdir(parents=True, exist_ok=True)

        headings = [
            "identifier",
            "name",
            "last_accessed_at",
            "last_accessed_by",
            "elevation_ft",
            "fuel",
            "comment",
            "colocated_with",
            "category",
        ]
        name_heading_index = headings.index("name") + 1  # insert dd/ddm column names after this
        csv_waypoints = [CsvWaypoint.loads(wp) for wp in self._waypoints]

        dd_headings = [
            *headings[:name_heading_index],
            "latitude_dd",
            "longitude_dd",
            *headings[name_heading_index:],
        ]
        dd_path = base_path.joinpath(self._csv_dd_name)
        with dd_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = DictWriter(f, fieldnames=dd_headings)
            writer.writeheader()
            writer.writerows([wp.dumps(inc_dd_lat_lon=True) for wp in csv_waypoints])
        self._logger.info("Output DD coordinate formatted waypoints CSV to: %s", dd_path.resolve())

        ddm_headings = [
            *headings[:name_heading_index],
            "latitude_ddm",
            "longitude_ddm",
            *headings[name_heading_index:],
        ]
        ddm_path = base_path.joinpath(self._csv_ddm_name)
        with ddm_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = DictWriter(f, fieldnames=ddm_headings)
            writer.writeheader()
            writer.writerows([wp.dumps(inc_ddm_lat_lon=True) for wp in csv_waypoints])
        self._logger.info("Output DDM coordinate formatted waypoints CSV to: %s", ddm_path.resolve())

    def dump_network_gpx(self) -> None:
        """
        Write network wide GPX file for use in GPS devices.

        Contains all routes and waypoints.

        File is named according to Air Unit conventions.
        """
        gpx = GPX()
        gpx.creator = self._gpx_creator
        gpx.waypoints = [GpxWaypoint.loads(wp).dumps() for wp in self._waypoints]
        gpx.routes = [GpxRoute.loads(r).dumps() for r in self._routes]

        path = self.output_path.joinpath("GPX") / self._gpx_name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open(mode="w") as f:
            # include trailing newline for comparison with reference outputs
            f.write(gpx.to_xml().rstrip("\n") + "\n")
        self._logger.info("Output network GPX to: %s", path.resolve())

    def dump_waypoints_fpl(self) -> None:
        """
        Write waypoints as a Garmin FPL file for use in aircraft GPS devices.

        File is named according to Air Unit conventions.
        """
        fpl = Fpl(waypoints=[FplWaypoint.loads(wp) for wp in self._waypoints])
        fpl.validate()

        path = self.output_path.joinpath("FPL") / self._fpl_waypoints_name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open(mode="w") as f:
            f.write(fpl.dumps().decode())
        self._logger.info("Output waypoints FPL to: %s", path.resolve())

    def dump_routes_fpl(self) -> None:
        """
        Write routes as Garmin FPL files for use in aircraft GPS devices.

        Routes are written as separate files as FPL doesn't support combined routes.

        Routes in this network are assumed to be exclusive, with route names starting with a zero padded route number
        suitable for use as the flight plan index, in the form '{route number} {route name}' (e.g. '03 X').

        Networks exceeding the supported route count are rejected before creating any output files.

        Networks with routes without a flight plan ID are rejected before creating any output files.

        Files are named according to Air Unit conventions.
        """
        max_routes = FplRoute.max_index_count
        if len(self._routes) > max_routes:
            msg = f"Cannot export more than {max_routes} FPL routes; network contains {len(self._routes)}."
            raise ValueError(msg)

        base_path = self.output_path.joinpath("FPL")
        base_path.mkdir(parents=True, exist_ok=True)

        for route in self._fpl_routes:
            fpl = Fpl(route=route)
            fpl.validate()

            route_path = base_path / route.file_name
            with route_path.open(mode="w") as f:
                f.write(fpl.dumps().decode())
            self._logger.info("Output route FPL to: %s", route_path.resolve())

    def dump_waypoints_report_pdf(self) -> None:
        """
        Write waypoints as a formatted PDF report for reference and printing.

        Waypoints are written using decimal degrees minutes (DDM) and YYYY-MMM-DD dates to suit the BAS Air Unit.

        File is named according to Air Unit conventions.
        """
        report = WaypointsReport(
            waypoints=[WaypointsReportWaypoint.loads(wp) for wp in self._waypoints],
            revision_date=self._revision_date,
        )

        path = self.output_path.joinpath("PDF") / self._pdf_name
        path.parent.mkdir(parents=True, exist_ok=True)
        output = PdfReport(content=report.dumps())
        output.dump(path)
        self._logger.info("Output waypoints report PDF to: %s", path.resolve())

    def log_summary(self) -> None:
        """Log summary information about network."""
        for line in self.summary.split("\n"):
            self._logger.info(line)

    def log_distribution_context(self) -> None:
        """
        Check context for metadata record distribution options is available for all outputs.

        Logs matched context for each file.
        """
        outputs = list(self.output_path.glob("**/*.*"))
        context = self.distribution_context

        if len(outputs) != len(context):
            msg = "Distribution options context and outputs have different lengths."
            raise RuntimeWarning(msg)

        self._logger.info("Outputs context:")
        for output in outputs:
            title, description = context[output.name]
            self._logger.info("- %s\n  - title: %s\n  - description: %s", output.name, title, description)
