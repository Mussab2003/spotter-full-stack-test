"""Gets three genuinely different routes out of any provider.

When a provider returns fewer, we ask it to pass through highways on either side
of the trip, and keep the results that are different enough and not much slower.
A provider that is slow to find alternatives gets both questions at once.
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
    rounds = list(SEARCH_ROUNDS)
    if provider.search_at_once:
        first_round = rounds.pop(0)
        jobs = (lambda: provider.fetch(request), lambda: _detours(provider, request, *first_round))
        direct, detours = map_in_threads(lambda job: job(), jobs, workers=2)
        routes = select_distinct(select_distinct(direct), detours)
    else:
        routes = select_distinct(provider.fetch(request))
    for road_class, offsets in rounds:
        if len(routes) == ROUTE_COUNT:
            break
        routes = select_distinct(routes, _detours(provider, request, road_class, offsets))
    return routes


def _detours(
    provider: RoutingProvider, request: RouteRequest, road_class: str, offsets: tuple[float, ...]
) -> list[Route]:
    """One round of the search: the routes through highways beside the trip."""
    sides = [offset_point(request.origin, request.destination, k) for k in offsets]
    vias = nearest_highways(sides, road_class)
    found = map_in_threads(lambda via: _detour(provider, request, via), vias, provider.detour_workers)
    return [route for routes in found for route in routes]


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
