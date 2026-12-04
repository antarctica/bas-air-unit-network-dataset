import logging
from datetime import UTC, date, datetime
from pathlib import Path

from environs import Env
from geojson import FeatureCollection, Point
from geojson.geometry import LineString
from lantern.lib.magic_distribution.arcgis.client import ArcGisClient
from lantern.lib.magic_distribution.arcgis.gis.dataclasses import Item as ArcGisItem

from bas_air_unit_network_dataset.models.base.route import Route
from bas_air_unit_network_dataset.models.base.waypoint import Waypoint
from bas_air_unit_network_dataset.networks.bas_air_unit_main import BasAirUnitMainNetwork

GEOM_PRECISION = 3


def _load_config() -> tuple[int, str, str, str, str, Path]:
    """Load logging, AGOL client credentials, layer IDs and outputs path from environment variables."""
    env = Env()
    env.read_env()
    with env.prefixed("AIRNET_VERIFY_"):
        return (
            logging.INFO,
            env.str("AGOL_CLIENT_ID"),  # client ID
            env.str("AGOL_CLIENT_SECRET"),  # client secret
            env.str("AGOL_LAYER_ID_WAYPOINTS"),  # waypoints layer ID
            env.str("AGOL_LAYER_ID_ROUTES"),  # routes layer ID
            Path(__file__).parent.parent / "./out",  # output path
        )


def _init_logging(logging_level: int) -> logging.Logger:
    """Initialise basic logging."""
    logging.basicConfig(
        level=logging_level, format="%(asctime)s [%(levelname)s] %(message)s", handlers=[logging.StreamHandler()]
    )
    logger = logging.getLogger("app")
    logger.setLevel(logging_level)
    return logger


def _get_features(arc_client: ArcGisClient, item_id: str) -> tuple[ArcGisItem, FeatureCollection]:
    """Get features from an ArcGIS feature layer."""
    item = arc_client.get_item(item_id)
    endpoint = arc_client.get_service_endpoint_for_item(item)
    if not endpoint:
        raise RuntimeError()
    return item, arc_client.fetch_fs_layer_features_geojson(endpoint)


def _parse_waypoints(logger: logging.Logger, fc: FeatureCollection) -> list[Waypoint]:
    """
    Parse feature collection representing waypoints into base Waypoint model instances.

    Normalises geometry values for consistent matching against route vertexes.
    """
    logger.info("Parsing waypoints ...")
    waypoints = []

    for feat in fc.features:
        logger.info("Processing waypoint feature: %s", feat.id)

        if feat.properties.get("id") == "SPOLE":
            # workaround Arc not returning a geometry near the pole
            feat.geometry = Point(
                coordinates=(-150.79566666666668, -89.96566666666666), validate=True, precision=GEOM_PRECISION
            )
        if feat.geometry is None or feat.geometry.coordinates is None:
            logger.error("Feature %s has no coordinates, skipping", feat.id)
            continue
        if feat.properties.get("id") is not None:
            feat.properties["identifier"] = feat.properties["id"]
        if feat.properties.get("last_accessed_at") is not None:
            feat.properties["last_accessed_at"] = (
                datetime.fromtimestamp(timestamp=int(feat.properties["last_accessed_at"]) / 1000, tz=UTC)
                .date()
                .isoformat()
            )

        # normalise waypoint precision to ensure consistent matching against route vertexes
        feat.geometry = Point(
            coordinates=feat.geometry.coordinates,
            precision=GEOM_PRECISION,
            validate=True,
        )

        try:
            waypoints.append(Waypoint.loads_feature(feat))
        except ValueError as e:
            logger.warning("Cannot load feature '%s' [%s]", feat.properties.get("identifier"), feat.id, exc_info=e)

    return waypoints


def _parse_routes(logger: logging.Logger, fc: FeatureCollection, waypoints: list[Waypoint]) -> list[Route]:
    """Parse feature collection representing routes into base Route model instances."""
    logger.info("Parsing routes ...")
    routes = []

    for feat in fc.features:
        logger.info("Processing route feature: %s", feat.id)

        if feat.properties.get("id") is not None:
            feat.properties["identifier"] = feat.properties["id"]

        # normalise vertex precision to ensure consistent matching against waypoints
        feat.geometry = LineString(
            coordinates=feat.geometry.coordinates,
            precision=GEOM_PRECISION,
            validate=True,
        )

        try:
            routes.append(Route.loads_feature(feat, reference_waypoints=waypoints))
        except ValueError as e:
            logger.warning("Cannot load route '%s' [%s]", feat.properties.get("identifier"), feat.id, exc_info=e)
        except KeyError as e:
            logger.warning(
                "Cannot load route '%s', one or more unknown waypoints", feat.properties.get("identifier"), exc_info=e
            )
    return routes


def _get_layer_last_update(arc_client: ArcGisClient, item: ArcGisItem) -> date:
    """Get last data update date for an ArcGIS item."""
    endpoint = arc_client.get_service_endpoint_for_item(item)
    if not endpoint:
        raise RuntimeError()
    return arc_client.get_fs_layer_last_data_update(service_endpoint=endpoint).date()


def _load_network(
    logger: logging.Logger, arc_client: ArcGisClient, waypoints_id: str, routes_id: str, output_path: Path
) -> BasAirUnitMainNetwork:
    """Load network from source layers."""
    logger.info("Fetching waypoint features ...")
    waypoint_item, waypoint_features = _get_features(arc_client=arc_client, item_id=waypoints_id)
    waypoints = _parse_waypoints(logger=logger, fc=waypoint_features)

    logger.info("Fetching route features ...")
    _route_item, route_features = _get_features(arc_client=arc_client, item_id=routes_id)
    routes = _parse_routes(logger=logger, fc=route_features, waypoints=waypoints)

    last_update = _get_layer_last_update(arc_client=arc_client, item=waypoint_item)
    network = BasAirUnitMainNetwork(
        logger=logger, update_at=last_update, output_path=output_path, waypoints=waypoints, routes=routes
    )
    logger.info("Loaded network: %s", network)
    return network


def _generate_outputs(network: BasAirUnitMainNetwork) -> None:
    """Output network components."""
    network.dump_waypoints_csv()
    network.dump_network_gpx()
    network.dump_waypoints_fpl()
    network.dump_routes_fpl()
    network.dump_waypoints_report_pdf()


def main() -> None:
    """Entrypoint."""
    logging_level, arc_client_id, arc_client_secret, waypoints_id, routes_id, outputs_path = _load_config()
    logger = _init_logging(logging_level)
    logger.info("Initialising ...")

    arc_client = ArcGisClient(logger=logger, app_client_id=arc_client_id, app_client_secret=arc_client_secret)

    network = _load_network(
        logger=logger,
        arc_client=arc_client,
        waypoints_id=waypoints_id,
        routes_id=routes_id,
        output_path=outputs_path,
    )
    _generate_outputs(network)

    # debug
    network.log_summary()
    network.log_distribution_context()

    logger.info("Script exited normally.")


if __name__ == "__main__":
    main()
