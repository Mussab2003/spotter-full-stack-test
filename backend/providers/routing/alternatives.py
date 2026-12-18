"""Gets three genuinely different routes out of any provider.

When a provider returns fewer, we ask it to pass through highways on either side
of the trip, and keep the results that are different enough and not much slower.
"""

from common.threads import map_in_threads
from core.geometry import Point, RoutePath, backtrack_miles, offset_point, overlap
from providers.http import NoRouteError, ProviderError

from .base import Route, RouteRequest, RoutingProvider
from .valhalla import nearest_highways

ROUTE_COUNT = 3
MAX_OVERLAP = 0.85
MAX_DETOUR = 1.75  # times the fastest route
# Where to look for extra routes: the smallest road class, and how far to each
# side in trip lengths. The wider round runs only if the first finds too few,
# such as on a lakeshore where one whole side is water.
SEARCH_ROUNDS = (
    ("trunk", (0.1, -0.1, 0.2, -0.2)),
    ("primary", (0.15, -0.15, 0.3, -0.3)),
)


def three_routes(provider: RoutingProvider, request: RouteRequest) -> list[Route]:
    routes = select_distinct(provider.fetch(request))
    for road_class, offsets in SEARCH_ROUNDS:
        if len(routes) == ROUTE_COUNT:
            break
        sides = [offset_point(request.origin, request.destination, k) for k in offsets]
        vias = nearest_highways(sides, road_class)
        # Two at a time, to be gentle on the shared public servers.
        detours = map_in_threads(lambda via: _detour(provider, request, via), vias, workers=2)
        routes = select_distinct(routes, [r for found in detours for r in found])
    return routes


def _detour(provider: RoutingProvider, request: RouteRequest, via: Point) -> list[Route]:
    try:
        return [r for r in provider.fetch(request, via) if not _has_spur(r.path)]
    except (ProviderError, NoRouteError):
        return []  # an optional extra must not break the trip


def _has_spur(path: RoutePath) -> bool:
    return backtrack_miles(path) > max(2.0, 0.01 * path.total_miles)


def select_distinct(routes: list[Route], extras: list[Route] = ()) -> list[Route]:
    """Keep up to three different routes: the API's own first, then the fastest extras."""

    def by_time(route):
        return route.path.total_hours

    chosen: list[Route] = []
    for route in sorted(routes, key=by_time) + sorted(extras, key=by_time):
        if len(chosen) == ROUTE_COUNT:
            break
        if chosen and by_time(route) > MAX_DETOUR * min(map(by_time, chosen)):
            continue
        if all(overlap(route.path, other.path) <= MAX_OVERLAP for other in chosen):
            chosen.append(route)
    return sorted(chosen, key=by_time)
