"""TomTom: truck routing at any distance, with traffic. Needs an API key."""

import re
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from django.conf import settings

from core.geometry import Point, RoutePath, Section
from providers import http
from providers.pace import Pace

from .base import METERS_PER_MILE, Route, RouteRequest, RoutingProvider, main_roads

KG_PER_LB = 0.45359237
REQUESTS_PER_SECOND = 5  # the free plan's limit; one search sends about this many
NO_ROUTE_CODES = {"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"}

DIRECTION = re.compile(r" [NSEW]$")  # "I-35 N" and "I-35 S" are the same road


class TomTomProvider(RoutingProvider):
    name = "tomtom"
    for_trucks = True
    # Asking TomTom for alternatives takes 7 to 17 seconds on a long trip, and one route takes 2.
    search_at_once = True
    detour_workers = 4  # a whole search round
    may_be_cached = False  # clause 11.4 of https://developer.tomtom.com/terms-and-conditions

    def __init__(self, api_key: str):
        self._api_key = api_key
        self._pace = Pace(REQUESTS_PER_SECOND)

    def can_handle(self, request: RouteRequest) -> bool:
        return bool(self._api_key)

    def fetch(self, request: RouteRequest, via: Point | None = None) -> list[Route]:
        stops = [request.origin, via, request.destination] if via else [request.origin, request.destination]
        locations = ":".join(f"{lat:.6f},{lon:.6f}" for lat, lon in stops)
        self._pace.wait()
        status, data = http.request_json(
            "GET",
            f"{settings.TOMTOM_URL}/routing/1/calculateRoute/{locations}/json",
            params=self._params(request),
            accept=(200, 400),
            max_wait=2,  # another provider is quicker than waiting
        )
        if status == 400:
            detail = data.get("detailedError") or {}
            if detail.get("code") in NO_ROUTE_CODES:
                raise http.NoRouteError
            raise http.ProviderError(f"TomTom error {detail.get('code')}: {detail.get('message')}")
        try:
            return [_parse(route) for route in data["routes"]]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise http.ProviderError("Unexpected TomTom response") from error

    def _params(self, request: RouteRequest) -> dict:
        soonest = datetime.now(UTC) + timedelta(minutes=1)
        return {
            "key": self._api_key,
            "departAt": max(request.departure, soonest).astimezone(UTC).isoformat(timespec="seconds"),
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": round(request.gross_lb * KG_PER_LB),
            # A standard US tractor with a 53 ft trailer, in meters.
            "vehicleLength": 21.3,
            "vehicleWidth": 2.6,
            "vehicleHeight": 4.11,
            "extendedRouteRepresentation": ["distance", "travelTime"],
            "instructionsType": "text",
        }


def _parse(route: dict) -> Route:
    points = [(p["latitude"], p["longitude"]) for leg in route["legs"] for p in leg["points"]]
    progress = route["progress"]
    if progress[0]["pointIndex"] != 0 or progress[-1]["pointIndex"] != len(points) - 1:
        raise ValueError("The progress does not cover the whole route")
    sections = [
        Section(
            a["pointIndex"],
            b["pointIndex"],
            (b["distanceInMeters"] - a["distanceInMeters"]) / METERS_PER_MILE,
            (b["travelTimeInSeconds"] - a["travelTimeInSeconds"]) / 3600,
        )
        for a, b in pairwise(progress)
    ]
    summary = route["summary"]
    path = RoutePath.from_sections(
        points, sections, summary["lengthInMeters"] / METERS_PER_MILE, summary["travelTimeInSeconds"] / 3600
    )
    return Route(path, _roads(route))


def _roads(route: dict) -> tuple[str, ...]:
    road_miles: dict[str, float] = {}
    instructions = route.get("guidance", {}).get("instructions", [])
    for step, following in pairwise(instructions):
        number = next(iter(step.get("roadNumbers") or []), None)
        name = DIRECTION.sub("", number) if number else step.get("street")
        if name:
            meters = following["routeOffsetInMeters"] - step["routeOffsetInMeters"]
            road_miles[name] = road_miles.get(name, 0) + meters / METERS_PER_MILE
    return main_roads(road_miles)
