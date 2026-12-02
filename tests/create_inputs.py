import json
from pathlib import Path

import geojson
from geojson import Feature, FeatureCollection, LineString, Point


def load_test_network(path: Path) -> dict:
    """Load network features from JSON file."""
    with path.open() as network_file:
        return json.load(network_file)


def convert_to_geojson(network: str, data: dict, path: Path) -> None:
    """Convert network features to GeoJSON."""
    fc = FeatureCollection(features=[])
    fc.network = network

    for waypoint in data["waypoints"]:
        properties = {
            "feature_type": "waypoint",
            "identifier": waypoint["identifier"],
        }
        for property_ in [
            "name",
            "last_accessed_at",
            "last_accessed_by",
            "colocated_with",
            "fuel",
            "elevation_ft",
            "comment",
            "category",
        ]:
            if property_ in waypoint and waypoint[property_] is not None:
                properties[property_] = waypoint[property_]

        feature = Feature(
            geometry=Point((waypoint["lon"], waypoint["lat"])),
            properties=properties,
        )
        fc.features.append(feature)

    for route in data["routes"]:
        coordinates = []
        for route_waypoint in route["waypoints"]:
            for waypoint in data["waypoints"]:
                if waypoint["identifier"] == route_waypoint["waypoint_designator"]:
                    coordinates.append((waypoint["lon"], waypoint["lat"]))
                    break

        feature = Feature(
            geometry=LineString(coordinates),
            properties={"feature_type": "route", "identifier": route["identifier"]},
        )
        fc.features.append(feature)

    with path.open(mode="w") as f:
        geojson.dump(fc, f, indent=True, sort_keys=True)


def main() -> None:
    """Entrypoint."""
    network_name = "test-network"
    base_path = Path(__file__).parent
    input_path = base_path / "resources" / "test-network" / f"{network_name}.json"
    output_path = base_path / "resources" / "test-network" / f"{network_name}.geojson"
    print(f"{input_path.resolve() =}")
    print(f"{output_path.resolve() =}")

    features = load_test_network(path=input_path)
    convert_to_geojson(network=network_name, data=features, path=output_path)


if __name__ == "__main__":
    main()
