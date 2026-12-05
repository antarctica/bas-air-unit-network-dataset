from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from gpxpy.gpx import GPXRoute, GPXRoutePoint, GPXWaypoint

if TYPE_CHECKING:
    from bas_air_unit_network_dataset.models.base.route import Route as BaseRoute
    from bas_air_unit_network_dataset.models.base.waypoint import Waypoint as BaseWaypoint


@dataclass
class Waypoint:
    """Waypoint for use in a GPX document."""

    identifier: str
    longitude: float
    latitude: float
    name: str | None
    comment: str | None = None

    @classmethod
    def loads(cls, waypoint: BaseWaypoint) -> Self:
        """Load a base waypoint as a GPX waypoint."""
        return cls(
            identifier=waypoint.identifier,
            name=waypoint.name,
            longitude=waypoint.geometry.coordinates[0],
            latitude=waypoint.geometry.coordinates[1],
            comment=waypoint.comment,
        )

    def dumps(self) -> GPXWaypoint:
        """
        Build an XML element for a GPX waypoint.

        Includes identity, geometry and optional name and comment.
        """
        return GPXWaypoint(
            latitude=self.latitude,
            longitude=self.longitude,
            name=self.identifier,
            description=self.name,
            comment=self.comment,
        )


@dataclass
class RouteWaypoint:
    """Route waypoint for use in a GPX document."""

    waypoint: Waypoint

    @classmethod
    def loads(cls, waypoint: BaseWaypoint) -> Self:
        """Load a base waypoint as a GPX route waypoint."""
        return cls(waypoint=Waypoint.loads(waypoint))

    def dumps(self) -> GPXRoutePoint:
        """Build an XML element for a GPX route waypoint."""
        return GPXRoutePoint(
            latitude=self.waypoint.latitude,
            longitude=self.waypoint.longitude,
            name=self.waypoint.identifier,
            description=self.waypoint.name,
            comment=self.waypoint.comment,
        )


@dataclass
class Route:
    """Route for use in a GPX document."""

    name: str | None
    waypoints: list[RouteWaypoint]

    @classmethod
    def loads(cls, route: BaseRoute) -> Self:
        """Load a base route as a GPX route."""
        return cls(name=route.name, waypoints=[RouteWaypoint.loads(waypoint) for waypoint in route.waypoints])

    def dumps(self) -> GPXRoute:
        """Build an XML element for a GPX route, including rout waypoints."""
        route = GPXRoute(name=self.name)
        for route_waypoint in self.waypoints:
            route.points.append(route_waypoint.dumps())
        return route
