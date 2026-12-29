import logging
from argparse import ArgumentParser
from decimal import Decimal
from heapq import nsmallest
from http import HTTPMethod
from math import asin, cos, radians, sin, sqrt

from geojson import Feature, FeatureCollection
from lantern.lib.magic_distribution.arcgis.client import ArcGisClient
from tasks.output_real_network import GEOM_PRECISION, get_features, init_logging, load_config  # local

from airnet.models.base.route import Route
from airnet.models.base.waypoint import Waypoint
from airnet.utils import parse_waypoints


def _nearest_waypoints(vertex: tuple[float, float], waypoints: list[Waypoint]) -> list[tuple[float, Waypoint]]:
    """Find the three closest waypoints by great-circle distance."""
    lon1, lat1 = map(radians, vertex)

    def distance_km(waypoint: Waypoint) -> float:
        coords = waypoint.geometry.coordinates
        lon2, lat2 = radians(coords[0]), radians(coords[1])
        h = sin((lat2 - lat1) / 2) ** 2
        h += cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
        return 2 * 6371.0 * asin(sqrt(min(1.0, h)))

    candidates = ((distance_km(wp), wp) for wp in waypoints)
    return nsmallest(3, candidates, key=lambda candidate: candidate[0])


def _is_rounding_mismatch(vertex: tuple[float, float], waypoint: Waypoint) -> bool:
    """Check whether the coordinates differ by at most one precision step per axis."""
    lon, lat = waypoint.geometry.coordinates[:2]
    step = Decimal(1).scaleb(-GEOM_PRECISION)
    dlon = abs(Decimal(str(vertex[0])) - Decimal(str(lon)))
    dlat = abs(Decimal(str(vertex[1])) - Decimal(str(lat)))
    return 0 < max(dlon, dlat) <= step


def _get_raw_coordinates(
    arc_client: ArcGisClient, item_id: str, *, object_id: int | str | None = None, waypoint_id: str | None = None
) -> list[tuple[Decimal, Decimal]]:
    """Read coordinates as sent by ArcGIS, bypassing GeoJSON geometry rounding."""
    item = arc_client.get_item(item_id)
    endpoint = arc_client.get_service_endpoint_for_item(item)
    if not endpoint:
        msg = f"No feature service endpoint for item {item_id!r}"
        raise ValueError(msg)

    params = {"outFields": "id", "returnGeometry": "true"}
    if object_id is not None and waypoint_id is None:
        params["objectIds"] = str(object_id)
        geometry_type = "LineString"
    elif waypoint_id is not None and object_id is None:
        escaped_id = waypoint_id.replace("'", "''")
        params["where"] = f"id = '{escaped_id}'"
        geometry_type = "Point"
    else:
        msg = "Specify exactly one route object ID or waypoint identifier"
        raise ValueError(msg)

    response = arc_client._request(
        method=HTTPMethod.GET,
        url=f"{endpoint.rstrip('/')}/0/query",
        format_="geojson",
        params=params,
    )
    features = response.json(parse_float=Decimal)["features"]
    geometry = features[0].get("geometry") if len(features) == 1 else None
    if not geometry or geometry["type"] != geometry_type:
        msg = f"Expected one {geometry_type} for {params} in item {item_id!r}"
        raise ValueError(msg)
    coords = geometry["coordinates"]
    positions = [coords] if geometry_type == "Point" else coords
    return [(Decimal(position[0]), Decimal(position[1])) for position in positions]


def _log_raw_coordinates(
    logger: logging.Logger,
    arc_client: ArcGisClient,
    feat: Feature,
    waypoints_id: str,
    routes_id: str,
    mismatches: list[tuple[int, str]],
) -> None:
    """Compare raw coordinates for the same route and vertex indices used in matching."""
    try:
        raw_route = _get_raw_coordinates(arc_client, routes_id, object_id=feat.get("id"))
    except ValueError as exc:
        logger.warning("Cannot inspect raw route coordinates: %s", exc)
        return

    if len(raw_route) != len(feat.geometry.coordinates):
        logger.warning("Cannot compare raw route %s: raw and rounded vertex counts differ", feat.id)
        return

    for i, waypoint_id in mismatches:
        lon, lat = raw_route[i]
        logger.info("ArcGIS raw route %s vertex [%s] lon/lat: (%s, %s)", feat.id, i, format(lon, "f"), format(lat, "f"))
        try:
            [(wp_lon, wp_lat)] = _get_raw_coordinates(arc_client, waypoints_id, waypoint_id=waypoint_id)
        except ValueError as exc:
            logger.warning("Cannot inspect raw waypoint %s coordinates: %s", waypoint_id, exc)
            continue
        logger.info("ArcGIS raw waypoint %s lon/lat: (%s, %s)", waypoint_id, format(wp_lon, "f"), format(wp_lat, "f"))


def _debug_route_waypoints(
    logger: logging.Logger,
    feat: Feature,
    waypoints: list[Waypoint],
    arc_client: ArcGisClient,
    waypoints_id: str,
    routes_id: str,
) -> None:
    """List of route waypoints for troubleshooting unmatched vertexes."""
    logger.info("Route feature used for matching:")
    logger.info(feat)
    logger.info("Route coordinates:")
    logger.info(feat.geometry.coordinates)

    index: dict[tuple[float, float], tuple[str, str | None]] = {
        (wp.geometry.coordinates[0], wp.geometry.coordinates[1]): (wp.identifier, wp.name) for wp in waypoints
    }

    mismatches: list[tuple[int, str]] = []
    total = len(feat.geometry.coordinates) - 1
    for i, vertex in enumerate(feat.geometry.coordinates):
        vertex_ = (vertex[0], vertex[1])
        if vertex_ in index:
            identifier, name = index[vertex_]
            logger.info(
                "✅ Vertex [%s/%s] %s matches waypoint %s '%s': ok", i, total, vertex_, identifier, name or "<un-named>"
            )
            continue

        _nearest = _nearest_waypoints(vertex_, waypoints)
        if _nearest and _nearest[0][0] == 0:
            wp = _nearest[0][1]
            logger.info(
                "🚨 Vertex [%s/%s] %s should be %s, %s '%s': exact match!",
                i,
                total,
                vertex_,
                (wp.lon, wp.lat),
                wp.identifier,
                wp.name or "<un-named>",
            )
            continue

        if _nearest and _is_rounding_mismatch(vertex_, _nearest[0][1]):
            km, wp = _nearest[0]
            logger.warning(
                "⚠️ Vertex [%s/%s] %s -> %s, %s '%s': possible rounding mismatch (%.3f km between rounded coordinates)",
                i,
                total,
                vertex_,
                (wp.lon, wp.lat),
                wp.identifier,
                wp.name or "<un-named>",
                km,
            )
            mismatches.append((i, wp.identifier))
            continue

        logger.error("❌ Unmatched vertex [%s/%s] %s:", i, total, vertex_)
        for km, wp in _nearest:
            logger.info(
                "  Nearby waypoint %s '%s' (%s, %s): %.3f km",
                wp.identifier,
                wp.name or "<un-named>",
                wp.lon,
                wp.lat,
                km,
            )

    if mismatches:
        _log_raw_coordinates(logger, arc_client, feat, waypoints_id, routes_id, mismatches)


def _parse_route(
    logger: logging.Logger,
    fc: FeatureCollection,
    waypoints: list[Waypoint],
    index: str,
    arc_client: ArcGisClient,
    waypoints_id: str,
    routes_id: str,
) -> None:
    """Try to parse a specified feature from feature collection routes into a base Route model instance."""
    index = f"0{index}" if len(index) == 1 else index
    logger.info("Attempting to parsing route index %s...", index)

    for feat in fc.features:
        if feat.properties.get("id") is not None:
            feat.properties["identifier"] = feat.properties["id"]
        if index not in feat.properties["identifier"]:
            logger.debug("Index '%s' not found in: %s", index, feat.properties["identifier"])
            continue
        logger.info("Found target route feature for '%s': %s", index, feat.id)

        try:
            logger.info(Route.loads_feature(feat, reference_waypoints=waypoints))
        except ValueError as e:
            logger.exception(
                "❌ Cannot load route '%s' [%s] - out of scope for this check.",
                feat.properties.get("identifier"),
                feat.id,
                exc_info=e,
            )
        except KeyError:
            logger.warning(
                "⚠️ Cannot load route '%s', one or more unknown waypoints.", feat.properties.get("identifier")
            )
            _debug_route_waypoints(
                logger=logger,
                feat=feat,
                waypoints=waypoints,
                arc_client=arc_client,
                waypoints_id=waypoints_id,
                routes_id=routes_id,
            )
        else:
            logger.info("✅ Route '%s' loaded ok.", feat.properties.get("identifier"))


def _load_waypoints(logger: logging.Logger, arc_client: ArcGisClient, waypoints_id: str) -> list[Waypoint]:
    """Load waypoints from source layer."""
    logger.info("Fetching waypoint features (default precision) ...")
    _waypoint_item, waypoint_features = get_features(arc_client=arc_client, item_id=waypoints_id)
    return parse_waypoints(logger=logger, fc=waypoint_features, geom_precision=GEOM_PRECISION)


def _load_route(
    logger: logging.Logger,
    arc_client: ArcGisClient,
    waypoints: list[Waypoint],
    waypoints_id: str,
    routes_id: str,
    route_index: str,
) -> None:
    """Load route from source layers."""
    logger.info("Fetching route feature id=%s (default precision)...", route_index)
    _route_index, route_features = get_features(arc_client=arc_client, item_id=routes_id)
    _parse_route(
        logger=logger,
        fc=route_features,
        waypoints=waypoints,
        index=route_index,
        arc_client=arc_client,
        waypoints_id=waypoints_id,
        routes_id=routes_id,
    )


def _get_cli_args() -> str:
    """Get command line arguments."""
    parser = ArgumentParser(description="Troubleshoot a route not loading due to unmatched waypoints.")
    parser.add_argument(
        "--index",
        type=str,
        help="Feature ID for route from GeoJSON (auto-incrementing value assigned by Arc)",
    )
    return parser.parse_args().index


def main() -> None:
    """Entrypoint."""
    logging_level, arc_client_id, arc_client_secret, waypoints_id, routes_id, _outputs_path = load_config()
    logger = init_logging(logging_level)
    logger.info("Initialising ...")

    route_index = _get_cli_args()

    arc_client = ArcGisClient(logger=logger, app_client_id=arc_client_id, app_client_secret=arc_client_secret)

    waypoints = _load_waypoints(logger=logger, arc_client=arc_client, waypoints_id=waypoints_id)
    _load_route(
        logger=logger,
        arc_client=arc_client,
        waypoints=waypoints,
        waypoints_id=waypoints_id,
        routes_id=routes_id,
        route_index=route_index,
    )

    logger.info("Script exited normally.")


if __name__ == "__main__":
    main()
