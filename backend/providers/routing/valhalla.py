"""Valhalla's public server: truck routing without a key, up to 1,500 km."""

import logging

from django.conf import settings

from core.geometry import Point, RoutePath, Section, decode_polyline, haversine_miles
from providers import http

from .base import Route, RouteRequest, RoutingProvider, main_roads

logger = logging.getLogger(__name__)

MAX_MILES = 932
NO_ROUTE_CODES = {170, 171, 442}
LB_PER_METRIC_TON = 2204.62


class ValhallaProvider(RoutingProvider):
    name = "valhalla"
    for_trucks = True

    def can_handle(self, request: RouteRequest) -> bool:
        return haversine_miles(request.origin, request.destination) < MAX_MILES

    def fetch(self, request: RouteRequest, via: Point | None = None) -> list[Route]:
        locations = [_location(request.origin), _location(request.destination)]
        if via:
            locations.insert(1, {**_location(via), "type": "through", "radius": 200})
        body = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {"truck": {"weight": round(request.gross_lb / LB_PER_METRIC_TON, 1)}},
            "units": "miles",
        }
        if not via:
            body["alternates"] = 2

        status, data = http.request_json("POST", f"{settings.VALHALLA_URL}/route", json=body, accept=(200, 400))
        if status == 400:
            code = data.get("error_code")
            if code in NO_ROUTE_CODES:
                raise http.NoRouteError
            raise http.ProviderError(f"Valhalla error {code}: {data.get('error')}")
        try:
            trips = [data["trip"], *(alternate["trip"] for alternate in data.get("alternates", []))]
            return [_parse(trip) for trip in trips]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise http.ProviderError("Unexpected Valhalla response") from error


def nearest_highways(points: list[Point], road_class: str) -> list[Point]:
    """Move each point onto the nearest road of this class or larger, dropping any without one."""
    body = {
        "costing": "truck",
        "verbose": False,
        "locations": [
            {**_location(point), "radius": 200, "search_filter": {"min_road_class": road_class}} for point in points
        ],
    }
    try:
        _, results = http.request_json("POST", f"{settings.VALHALLA_URL}/locate", json=body)
        edges = [result["edges"][0] for result in results if result.get("edges")]
        return [(edge["correlated_lat"], edge["correlated_lon"]) for edge in edges]
    except (http.ProviderError, KeyError, TypeError, AttributeError):
        logger.warning("Could not look up nearby highways", exc_info=True)
        return []


def _location(point: Point) -> dict:
    return {"lat": point[0], "lon": point[1]}


def _parse(trip: dict) -> Route:
    points, sections, road_miles = [], [], {}
    for leg in trip["legs"]:
        offset = len(points)
        points += decode_polyline(leg["shape"], precision=6)
        for step in leg["maneuvers"]:
            sections.append(
                Section(
                    offset + step["begin_shape_index"],
                    offset + step["end_shape_index"],
                    step["length"],
                    step["time"] / 3600,
                )
            )
            for name in step.get("street_names", [])[:1]:
                road_miles[name] = road_miles.get(name, 0) + step["length"]
    summary = trip["summary"]
    path = RoutePath.from_sections(points, sections, summary["length"], summary["time"] / 3600)
    return Route(path, main_roads(road_miles))
