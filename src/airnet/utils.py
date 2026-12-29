from __future__ import annotations

import warnings
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from geojson import FeatureCollection, Point

from airnet.models.base.route import Route
from airnet.models.base.waypoint import Waypoint

if TYPE_CHECKING:
    import logging


def _convert_coordinate_dd_2_ddm(
    coordinate: float, positive_symbol: str, negative_symbol: str, *, decimal_places: int = 6
) -> tuple[int, float, str]:
    """
    Convert a coordinate axis from decimal degrees (DD) to degrees decimal minutes (DDM).

    Minutes are rounded to the requested precision, carrying into degrees when they round to 60.

    For example, a coordinate value of '-69.91516669280827' with positive symbol 'N' and negative 'S' returns:
    `(69, 54.910002, 'S')`.
    """
    absolute_coordinate = abs(coordinate)
    degree = int(absolute_coordinate)
    minutes = round((absolute_coordinate - degree) * 60.0, decimal_places)
    if minutes >= 60:  # noqa: PLR2004
        degree += 1
        minutes = 0.0
    sign = positive_symbol if coordinate >= 0 else negative_symbol

    return degree, minutes, sign


def convert_coordinate_dd_2_ddm(lon: float, lat: float) -> tuple[str, str]:
    """
    Convert coordinate from decimal degrees (DD) to degrees decimal minutes (DDM).

    The DDM representation is used by pilots and is an output only format. Minutes are rounded to 3 decimal places.

    For example, a coordinate of '-50.846166657283902, -69.91516669280827' (lon, lat) returns:
    `("50° 50.769' W", "69° 54.910' S")` (longitude, latitude).

    For example, a coordinate of '10.05, -20.1' (lon, lat) returns:
    `("10° 03.000' E", "20° 06.000' S")`.
    """
    lon_degree, lon_minutes, lon_sign = _convert_coordinate_dd_2_ddm(lon, positive_symbol="E", negative_symbol="W")
    lat_degree, lat_minutes, lat_sign = _convert_coordinate_dd_2_ddm(lat, positive_symbol="N", negative_symbol="S")

    return (
        f"{int(lon_degree)}° {lon_minutes:06.3f}' {lon_sign}",
        f"{int(lat_degree)}° {lat_minutes:06.3f}' {lat_sign}",
    )


def convert_coordinate_dd_2_ddm_padded(lon: float, lat: float) -> tuple[str, str]:
    """
    Convert coordinate from decimal degrees (DD) to degrees decimal minutes (DDM) with padding and rounding.

    In this format values use fixed padding for easier reading in tabular form.
    Minutes are rounded to 3 decimal places and displayed with 3 decimal places.

    For example, a coordinate of '-50.846166657283902, -69.91516669280827' (lon, lat) becomes:
    `("050° 50.770' W", "69° 54.910' S")`.
    """
    lon_degree, lon_minutes, lon_sign = _convert_coordinate_dd_2_ddm(
        lon, positive_symbol="E", negative_symbol="W", decimal_places=3
    )
    lat_degree, lat_minutes, lat_sign = _convert_coordinate_dd_2_ddm(
        lat, positive_symbol="N", negative_symbol="S", decimal_places=3
    )

    return (
        f"{str(int(lon_degree)).zfill(3)}° {f'{lon_minutes:.3f}'.zfill(6)}' {lon_sign}",
        f"{str(int(lat_degree)).zfill(2)}° {f'{lat_minutes:.3f}'.zfill(6)}' {lat_sign}",
    )


def file_name_with_date(name: str) -> str:
    """
    Generate file name string with placeholder replaced by current date.

    This function is intended for use in generating date stamped file names. The date value is formatted as
    'YYYY_MM_DD'. The input file name must contain the placeholder '{{date}}' to be correctly substituted.

    For example if today's date is May 24th 2014, an input of: 'foo-{{date}}' is returned as 'foo-2014_05_24'.
    """
    return name.replace("{{date}}", f"{datetime.now(tz=UTC).date().strftime('%Y_%m_%d')}")


def parse_waypoints(logger: logging.Logger, fc: FeatureCollection, geom_precision: int) -> list[Waypoint]:
    """
    Parse a feature collection representing waypoints into base Waypoint model instances.

    Assumes features originate from the authoritative ArcGIS feature layer.

    Features must contain an 'id' property for use as an identifier.

    Applies fixes for certain waypoints and basic checks for known issues.

    `geom_precision` is needed to produce consistent values where feature coordinates need adding/changing.

    Features that cannot be loaded as Waypoints are skipped.
    """
    logger.info("Parsing waypoints ...")
    waypoints = []

    for feat in fc.features:
        feat_id = feat.get("id", "-")
        logger.info("Processing waypoint feature: %s", feat_id)

        feat.properties["identifier"] = feat.properties["id"]
        feat_id = feat.properties["identifier"]

        if feat.properties.get("id") == "SPOLE":
            # workaround Arc not returning a geometry near the pole
            feat.geometry = Point(
                coordinates=(-150.79566666666668, -89.96566666666666), validate=True, precision=geom_precision
            )
        if feat.geometry is None or feat.geometry.coordinates is None:
            logger.error("Feature '%s' has no coordinates, skipping", feat_id)
            continue

        if feat.properties.get("last_accessed_at") is not None:
            feat.properties["last_accessed_at"] = (
                datetime.fromtimestamp(timestamp=int(feat.properties["last_accessed_at"]) / 1000, tz=UTC)
                .date()
                .isoformat()
            )

        try:
            waypoints.append(Waypoint.loads_feature(feat))
        except ValueError as e:
            logger.warning("Cannot load feature '%s'", feat_id, exc_info=e)

    return waypoints


def parse_routes(logger: logging.Logger, fc: FeatureCollection, waypoints: list[Waypoint]) -> list[Route]:
    """
    Parse a feature collection representing routes into base Route model instances.

    Assumes features originate from the authoritative ArcGIS feature layer.

    Features must contain an 'id' property for use as an identifier.

    Features that cannot be loaded as Routes are skipped.
    """
    logger.info("Parsing routes ...")
    routes = []

    for feat in fc.features:
        feat_id = feat.get("id", "-")
        logger.info("Processing route feature: %s", feat_id)

        feat.properties["identifier"] = feat.properties["id"]
        feat_id = feat.properties["identifier"]

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", UserWarning)
            try:
                routes.append(Route.loads_feature(feat, reference_waypoints=waypoints))
            except ValueError as e:
                logger.warning("Cannot load route '%s', skipping", feat_id, exc_info=e)
            except KeyError as e:
                logger.warning("Cannot load route '%s', one or more unknown waypoints, skipping", feat_id, exc_info=e)
        for warning in caught:
            if issubclass(warning.category, UserWarning):
                logger.info("Route '%s': %s", feat_id, warning.message)
            else:
                warnings.showwarning(
                    warning.message,
                    warning.category,
                    warning.filename,
                    warning.lineno,
                )

    return routes
