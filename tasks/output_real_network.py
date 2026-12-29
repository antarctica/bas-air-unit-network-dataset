import logging
from datetime import date
from pathlib import Path

from environs import Env
from geojson import FeatureCollection
from lantern.lib.magic_distribution.arcgis.client import ArcGisClient
from lantern.lib.magic_distribution.arcgis.gis.dataclasses import Item as ArcGisItem

from airnet.networks.bas_air_unit_main import BasAirUnitMainNetwork
from airnet.utils import parse_routes, parse_waypoints

GEOM_PRECISION = 3


def load_config() -> tuple[int, str, str, str, str, Path]:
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


def init_logging(logging_level: int) -> logging.Logger:
    """Initialise basic logging."""
    logging.basicConfig(
        level=logging_level, format="%(asctime)s [%(levelname)s] %(message)s", handlers=[logging.StreamHandler()]
    )
    logger = logging.getLogger("app")
    logger.setLevel(logging_level)
    return logger


def get_features(arc_client: ArcGisClient, item_id: str) -> tuple[ArcGisItem, FeatureCollection]:
    """Get features from an ArcGIS feature layer."""
    item = arc_client.get_item(item_id)
    endpoint = arc_client.get_service_endpoint_for_item(item)
    if not endpoint:
        raise RuntimeError()
    return item, arc_client.fetch_fs_layer_features_geojson(endpoint, precision=GEOM_PRECISION)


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
    waypoint_item, waypoint_features = get_features(arc_client=arc_client, item_id=waypoints_id)
    waypoints = parse_waypoints(logger=logger, fc=waypoint_features, geom_precision=GEOM_PRECISION)

    logger.info("Fetching route features ...")
    _route_item, route_features = get_features(arc_client=arc_client, item_id=routes_id)
    routes = parse_routes(logger=logger, fc=route_features, waypoints=waypoints)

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
    logging_level, arc_client_id, arc_client_secret, waypoints_id, routes_id, outputs_path = load_config()
    logger = init_logging(logging_level)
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
