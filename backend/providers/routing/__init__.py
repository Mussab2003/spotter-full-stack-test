"""Truck routes from several companies, in order of preference."""

from django.conf import settings

from .alternatives import ROUTE_COUNT
from .base import Route, RouteRequest, RouteSet, RoutingProvider
from .finder import RouteFinder
from .osrm import OsrmProvider
from .tomtom import TomTomProvider
from .valhalla import ValhallaProvider

__all__ = ["ROUTE_COUNT", "Route", "RouteRequest", "RouteSet", "RoutingProvider", "find_routes", "route_finder"]

# Best first. Each later provider is used only when the ones before it can't answer.
route_finder = RouteFinder(
    [
        TomTomProvider(settings.TOMTOM_API_KEY),
        ValhallaProvider(),
        OsrmProvider(),
    ]
)


def find_routes(request: RouteRequest) -> RouteSet:
    return route_finder.find(request)
