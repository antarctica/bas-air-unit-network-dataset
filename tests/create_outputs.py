import logging
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

import geojson
from geojson import FeatureCollection, GeoJSON

from bas_air_unit_network_dataset.models.base.route import Route
from bas_air_unit_network_dataset.models.base.waypoint import Waypoint
from bas_air_unit_network_dataset.networks.bas_air_unit_main import BasAirUnitMainNetwork

GEOM_PRECISION = 3


def init_logging(logging_level: int) -> logging.Logger:
    """Initialise basic logging."""
    logging.basicConfig(
        level=logging_level, format="%(asctime)s [%(levelname)s] %(message)s", handlers=[logging.StreamHandler()]
    )
    logger = logging.getLogger("app")
    logger.setLevel(logging_level)
    return logger


def _decode_geojson(obj: dict[str, object], *, precision: int) -> dict[str, object]:
    """GeoJSON constructor hook for setting a target coordinate precision."""
    if obj.get("type") in ("Point", "LineString") and "coordinates" in obj:
        obj = {**obj, "precision": precision}
    return GeoJSON.to_instance(obj)


def _split_geojson(source: Path) -> tuple[FeatureCollection, FeatureCollection]:
    """
    Divide test network feature collection into routes and waypoints.

    Also set consistent coordinate precision.
    """
    waypoints = FeatureCollection(features=[])
    routes = FeatureCollection(features=[])
    with source.open() as f:
        fc = geojson.load(f, object_hook=partial(_decode_geojson, precision=GEOM_PRECISION))
        for feat in fc.features:
            if feat.properties["feature_type"] == "waypoint":
                waypoints.features.append(feat)
            elif feat.properties["feature_type"] == "route":
                routes.features.append(feat)
    return waypoints, routes


def run(logger: logging.Logger, input_path: Path, output_path: Path, updated_date: date | None = None) -> None:
    """Create outputs."""
    updated_at = updated_date or datetime.now(tz=UTC).date()
    waypoint_features, route_features = _split_geojson(input_path)

    waypoints = [Waypoint.loads_feature(wp) for wp in waypoint_features.features]
    routes = [Route.loads_feature(feature=r, reference_waypoints=waypoints) for r in route_features.features]
    network = BasAirUnitMainNetwork(
        logger=logger, update_at=updated_at, output_path=output_path, waypoints=waypoints, routes=routes
    )

    network.dump_waypoints_csv()
    network.dump_network_gpx()
    network.dump_waypoints_fpl()
    network.dump_routes_fpl()
    network.dump_waypoints_report_pdf()

    network.log_summary()
    network.log_distribution_context()


def main() -> None:
    """Entrypoint."""
    base_path = Path(__file__).parent
    input_path = base_path / "resources" / "test-network" / "test-network.geojson"
    output_path = base_path / "out"

    logger = init_logging(logging_level=logging.INFO)
    logger.info("Input path: %s", input_path.resolve())
    logger.info("Output path: %s", input_path.resolve())

    run(logger=logger, input_path=input_path, output_path=output_path)


if __name__ == "__main__":
    main()
