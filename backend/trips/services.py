"""Runs a trip end to end: places, routes, weather, risk and ranking."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from common.threads import map_in_threads
from core.geometry import Point, haversine_miles
from core.planner import RouteReport, score_route
from core.ranking import rank
from providers.geocoding import Place, geocode, timezone_at
from providers.http import PlaceNotFoundError
from providers.routing import Route, RouteRequest, RouteSet, find_routes
from providers.weather import load_forecasts

from .corridor import corridor_points
from .exceptions import InvalidTrip

MIN_TRIP_MILES = 0.5
PAST_GRACE = timedelta(hours=1)  # a form left open for a while should still work
MAX_AHEAD = timedelta(days=365)
HEATMAP_HOURS = 48
ROUTE_LETTERS = "ABC"


@dataclass(frozen=True)
class TripRequest:
    origin: str | Point
    destination: str | Point
    departure: datetime  # without a time zone, it means local time at the origin
    load_lb: float
    checkpoint_miles: int


@dataclass(frozen=True)
class Trip:
    """A request with its places found, its departure fixed in time, and its routes."""

    origin: Place
    destination: Place
    departure: datetime
    load_lb: float
    checkpoint_miles: int
    found: RouteSet

    @property
    def weather_end(self) -> datetime:
        """Covers the slowest route and the heatmap, so both share cached forecasts."""
        slowest = max(r.path.total_hours for r in self.found.routes)
        return self.departure + timedelta(hours=max(slowest, HEATMAP_HOURS))


@dataclass(frozen=True)
class RankedRoute:
    letter: str  # A is the fastest; the order of the list is the safety ranking
    route: Route
    report: RouteReport


@dataclass(frozen=True)
class TripPlan:
    trip: Trip
    ranked: list[RankedRoute]  # best first
    corridor: list[Point]  # where the heatmap will ask for weather
    forecast_failed: bool
    used_backup_weather: bool


def prepare_trip(request: TripRequest) -> Trip:
    places = [("origin", request.origin), ("destination", request.destination)]
    origin, destination = map_in_threads(lambda place: _resolve(*place), places, workers=2)
    start, end = (origin.lat, origin.lon), (destination.lat, destination.lon)
    if haversine_miles(start, end) < MIN_TRIP_MILES:
        raise InvalidTrip("The origin and destination are the same place.", "destination")
    departure = resolve_departure(request.departure, timezone_at(*start), datetime.now(UTC))
    found = find_routes(RouteRequest(start, end, departure, request.load_lb))
    return Trip(origin, destination, departure, request.load_lb, request.checkpoint_miles, found)


def _resolve(field: str, value: str | Point) -> Place:
    if not isinstance(value, str):
        return Place(f"{value[0]:.4f}, {value[1]:.4f}", *value)
    try:
        return geocode(value)
    except PlaceNotFoundError:
        raise InvalidTrip(f'No place found for "{value}".', field) from None


def resolve_departure(departure: datetime, origin_zone: ZoneInfo, now: datetime) -> datetime:
    """Return the departure in UTC, so adding driving hours is safe across clock changes."""
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=origin_zone)
    try:
        departure = departure.astimezone(UTC)
    except OverflowError:
        raise InvalidTrip("Enter a valid departure date.", "departure") from None
    if departure < now - PAST_GRACE:
        raise InvalidTrip("The departure time is in the past.", "departure")
    if departure > now + MAX_AHEAD:
        raise InvalidTrip("The departure must be within the next year.", "departure")
    return departure


def plan_trip(request: TripRequest) -> TripPlan:
    trip = prepare_trip(request)
    routes = trip.found.routes
    points = [
        (position.lat, position.lon)
        for route in routes
        for position in map(route.path.at, route.path.checkpoint_miles(trip.checkpoint_miles))
    ]
    grid = load_forecasts(points, trip.departure, trip.weather_end)
    reports = [
        score_route(route.path, trip.departure, trip.load_lb, trip.checkpoint_miles, grid.weather_at)
        for route in routes
    ]
    entries = {id(report): RankedRoute(*entry, report) for *entry, report in zip(ROUTE_LETTERS, routes, reports)}
    ranked = [entries[id(report)] for report in rank(reports)]
    corridor = corridor_points([route.path for route in routes], trip.checkpoint_miles)
    return TripPlan(trip, ranked, corridor, grid.failed, grid.used_backup)
