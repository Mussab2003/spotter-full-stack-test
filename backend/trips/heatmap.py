"""The 48-hour forecast for the whole corridor, so the slider never waits on a request."""

from dataclasses import dataclass
from datetime import timedelta

from core.geometry import MILES_PER_DEGREE, Point, haversine_miles, offset_point
from core.risk import Risk, classify
from core.weather import Weather
from providers.routing import Route
from providers.weather import load_forecasts

from .services import HEATMAP_HOURS, Trip, TripRequest, prepare_trip

MIN_GAP_MILES = 15
ROWS = 30


@dataclass(frozen=True)
class HeatmapPoint:
    lat: float
    lon: float
    weather: list[Weather]  # one per hour, starting at departure
    risk: list[Risk | None]


@dataclass(frozen=True)
class Heatmap:
    trip: Trip
    points: list[HeatmapPoint]
    forecast_failed: bool
    used_backup_weather: bool


def build_heatmap(request: TripRequest) -> Heatmap:
    trip = prepare_trip(request)
    corridor = corridor_points(trip.found.routes, trip.checkpoint_miles)
    grid = load_forecasts(corridor, trip.departure, trip.weather_end)
    times = [trip.departure + timedelta(hours=hour) for hour in range(HEATMAP_HOURS + 1)]
    points = []
    for lat, lon in corridor:
        weather = [grid.weather_at(lat, lon, time) for time in times]
        risk = [classify(w.wind_mph, w.rain_in_hr, w.snow_in_hr, trip.load_lb) for w in weather]
        points.append(HeatmapPoint(lat, lon, weather, risk))
    return Heatmap(trip, points, grid.failed, grid.used_backup)


def corridor_points(routes: list[Route], spacing: int) -> list[Point]:
    """Points on and beside every route, without near-duplicates.

    Where possible the on-route points are the plan's own checkpoints, whose
    forecasts are already cached. The weather API limits locations per minute.
    """
    longest = max(r.path.total_miles for r in routes)
    gap = max(MIN_GAP_MILES, longest / ROWS)
    if spacing <= gap:
        gap = round(gap / spacing) * spacing
    cells: dict[tuple[int, int], Point] = {}
    for route in routes:
        path = route.path
        line = [(p.lat, p.lon) for p in map(path.at, path.checkpoint_miles(gap))]
        for i, point in enumerate(line):
            before, after = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
            for lat, lon in (point, *_beside(point, before, after, gap)):
                key = (round(lat * MILES_PER_DEGREE / gap), round(lon * MILES_PER_DEGREE / gap))
                cells.setdefault(key, (lat, lon))
    return list(cells.values())


def _beside(point: Point, before: Point, after: Point, miles: float) -> list[Point]:
    """The points `miles` to the left and right of the direction of travel."""
    length = haversine_miles(before, after)
    if length == 0:
        return []
    middle = offset_point(before, after, 0)
    sides = (offset_point(before, after, sign * miles / length) for sign in (1, -1))
    return [(point[0] + lat - middle[0], point[1] + lon - middle[1]) for lat, lon in sides]
