"""What every routing provider must offer, and the types they share.

To add a company: subclass `RoutingProvider` in its own module, then add it to
the list in `providers/routing/__init__.py`.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from core.geometry import Point, RoutePath

METERS_PER_MILE = 1609.344
EMPTY_TRUCK_LB = 35_000  # a typical tractor with an empty trailer
MAX_GROSS_LB = 80_000  # the US limit; heavier trucks need a permit and its set route


@dataclass(frozen=True)
class RouteRequest:
    origin: Point
    destination: Point
    departure: datetime  # with a time zone
    load_lb: float

    @property
    def gross_lb(self) -> float:
        """Truck plus load, which is what road and bridge limits apply to."""
        return min(EMPTY_TRUCK_LB + self.load_lb, MAX_GROSS_LB)


@dataclass(frozen=True)
class Route:
    path: RoutePath
    roads: tuple[str, ...]


@dataclass(frozen=True)
class RouteSet:
    engine: str
    for_trucks: bool
    routes: list[Route]
    may_be_cached: bool = True


class RoutingProvider(ABC):
    """One company's routing API."""

    name: str
    for_trucks: bool
    # True asks for the direct route and the detours together, for services that are slow
    # to find alternatives. It costs more requests, so it is not for shared public servers.
    search_at_once = False
    detour_workers = 2  # detours requested at the same time
    may_be_cached = True  # some companies' terms forbid keeping their routes on a server

    def can_handle(self, request: RouteRequest) -> bool:
        """False skips this provider without calling it (no key, trip too long)."""
        return True

    @abstractmethod
    def fetch(self, request: RouteRequest, via: Point | None = None) -> list[Route]:
        """Return the provider's routes, or only those passing through `via`.

        Raise NoRouteError when no road connects the places, and ProviderError
        for any other failure, so that the next provider is tried.
        """


def main_roads(road_miles: dict[str, float], count: int = 3) -> tuple[str, ...]:
    return tuple(sorted(road_miles, key=road_miles.get, reverse=True)[:count])
