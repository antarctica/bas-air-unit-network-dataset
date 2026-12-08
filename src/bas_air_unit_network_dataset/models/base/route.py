from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar, Self
from warnings import warn

if TYPE_CHECKING:
    from geojson import Feature
    from geojson.geometry import LineString

    from bas_air_unit_network_dataset.models.base.waypoint import Waypoint


@dataclass
class Route:
    """
    A known, planned, path between an origin and destination location.

    Routes are containers or namespaces identifying a path that has been pre-planned. Each route has a name and an
    ordered list of Waypoint instances representing the locations that make up its path.

    Routes are templates of paths that can then be followed in a particular journey, each forming a track (and are a
    distinct concept not represented by this library). Routes typically represent regularly travelled paths but this
    isn't required.

    Routes are not spatial features directly, but a linestring geometry can be derived from the point geometry of each
    waypoint associated with the route.

    This class is an abstract representation of a route concept, independent of any specific formats or encodings. It
    includes methods for representing the route and its path - either whole or as origin and destination waypoints.

    Properties:
    - `name`: descriptive name for the route
    - `waypoints`: route waypoints, listed in route order

    See the 'Information Model' section of the library README for more information.
    """

    _name_max_length: ClassVar[int] = 25
    _rounding_limit: ClassVar[Decimal] = Decimal("0.001")

    name: str
    waypoints: list[Waypoint] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Post-initialisation validation and processing."""
        if len(self.name) > self._name_max_length:
            msg = f"Names must be {self._name_max_length} characters or less. {self.name!r} is {len(self.name)}."
            raise ValueError(msg) from None

        if len(self.waypoints) < 1:
            msg = "Routes must contain at least one waypoint."
            raise ValueError(msg) from None

    def __repr__(self) -> str:
        """String representation."""
        start = self.first_waypoint.identifier.ljust(6)
        end = self.last_waypoint.identifier.ljust(6)

        return f"<Route {self.name.ljust(25, '_')} :- {len(self.waypoints)} waypoints, Start/End: {start} / {end}>"

    def __len__(self) -> int:
        """Waypoints in route."""
        return len(self.waypoints)

    @property
    def first_waypoint(self) -> Waypoint:
        """First waypoint in route."""
        return self.waypoints[0]

    @property
    def last_waypoint(self) -> Waypoint:
        """Last waypoint in route."""
        return self.waypoints[-1]

    @staticmethod
    def _find_rounding_match(
        vertex: tuple[float, float], index: dict[tuple[float, float], Waypoint]
    ) -> Waypoint | None:
        """
        Attempt to account for rounding errors due to mismatched coordinate precision between vertexes and waypoints.

        Look for and return a waypoint within a tolerance of the vertex rather than requiring an exact match.
        """
        lon, lat = (Decimal(str(value)) for value in vertex)
        match = None
        for (wp_lon, wp_lat), waypoint in index.items():
            dlon = abs(lon - Decimal(str(wp_lon)))
            dlat = abs(lat - Decimal(str(wp_lat)))
            if 0 < max(dlon, dlat) <= Route._rounding_limit:
                if match is not None:
                    return None
                match = waypoint
        return match

    @staticmethod
    def _resolve_waypoints(geom: LineString, waypoints: list[Waypoint]) -> list[Waypoint]:
        """
        Determine waypoints within a route based on waypoint coordinates.

        Finds a waypoint corresponding to each node within a linestring geometry, preserving node order.

        Coordinates must therefore:
        - match exactly, or very closely
        - not overlap

        When matching vertexes to waypoints:
        - exact coordinate matches are preferred
        - a waypoint within 0.001 degrees on each axis is used as a fallback match with a warning
        - non or ambiguous matches raise a `KeyError` for the vertex coordinates

        This nearest neighbour logic is needed due to internal differences in rounding within Arc feature services,
        where values at a target precision can be rounded differently. E.g. -69.8454999 and -69.8455001 round to
         -69.845 and -69.846 at three decimal places.
        """
        index: dict[tuple[float, float], Waypoint] = {
            (wp.geometry.coordinates[0], wp.geometry.coordinates[1]): wp for wp in waypoints
        }
        resolved = []
        for node in geom.coordinates:
            vertex = (node[0], node[1])
            try:
                waypoint = index[vertex]
            except KeyError:
                waypoint = Route._find_rounding_match(vertex, index)
                if waypoint is None:
                    raise
                corrected = tuple(waypoint.geometry.coordinates[:2])
                warn(
                    f"Route vertex {vertex} matched waypoint {waypoint.identifier!r} at {corrected} "
                    "after correcting a possible rounding mismatch.",
                    stacklevel=3,
                )
            resolved.append(waypoint)
        return resolved

    @classmethod
    def loads_feature(cls, feature: Feature, reference_waypoints: list[Waypoint]) -> Self:
        """Create a Route from a GeoJSON linestring feature and reference Waypoints."""
        return cls(
            name=feature.properties["identifier"],
            waypoints=Route._resolve_waypoints(geom=feature.geometry, waypoints=reference_waypoints),
        )
