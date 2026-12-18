"""OSRM's public server: any distance without a key, but car routes only."""

from django.conf import settings

from core.geometry import Point, RoutePath, Section, decode_polyline
from providers import http

from .base import METERS_PER_MILE, Route, RouteRequest, RoutingProvider, main_roads

MAX_SNAP_MILES = 30


class OsrmProvider(RoutingProvider):
    name = "osrm"
    for_trucks = False

    def fetch(self, request: RouteRequest, via: Point | None = None) -> list[Route]:
        stops = [request.origin, via, request.destination] if via else [request.origin, request.destination]
        coordinates = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in stops)
        # The steps carry the full line, so the separate overview would only repeat it.
        params = {"overview": "false", "geometries": "polyline6", "steps": "true", "continue_straight": "true"}
        if not via:
            params["alternatives"] = 3
        status, data = http.request_json(
            "GET", f"{settings.OSRM_URL}/route/v1/driving/{coordinates}", params=params, accept=(200, 400)
        )
        code = data.get("code")
        if code in ("NoRoute", "NoSegment"):
            raise http.NoRouteError
        if status != 200 or code != "Ok":
            raise http.ProviderError(f"OSRM error {code}: {data.get('message')}")
        try:
            # OSRM snaps to the nearest road at any distance, even from mid-ocean.
            ends = (data["waypoints"][0], data["waypoints"][-1])
            if any(end["distance"] / METERS_PER_MILE > MAX_SNAP_MILES for end in ends):
                raise http.NoRouteError
            return [_parse(route) for route in data["routes"]]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise http.ProviderError("Unexpected OSRM response") from error


def _parse(route: dict) -> Route:
    points, sections, road_miles = [], [], {}
    for leg in route["legs"]:
        for step in leg["steps"]:
            shape = decode_polyline(step["geometry"], precision=6)
            miles = step["distance"] / METERS_PER_MILE
            sections.append(Section(len(points), len(points) + len(shape) - 1, miles, step["duration"] / 3600))
            points += shape
            name = (step.get("ref") or step.get("name") or "").split(";")[0].strip()
            if name:
                road_miles[name] = road_miles.get(name, 0) + miles
    total_miles = route["distance"] / METERS_PER_MILE
    path = RoutePath.from_sections(points, sections, total_miles, route["duration"] / 3600)
    return Route(path, main_roads(road_miles))
