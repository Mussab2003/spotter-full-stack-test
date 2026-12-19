"""The 48-hour forecast for the whole corridor, so the slider never waits on a request."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from core.geometry import Point
from core.risk import Risk, classify
from core.weather import Weather
from providers.geocoding import timezone_at
from providers.weather import load_forecasts

from .services import HEATMAP_HOURS, resolve_departure


@dataclass(frozen=True)
class HeatmapRequest:
    """The points come from the plan, so the heatmap never needs the routes again."""

    points: list[Point]
    departure: datetime
    load_lb: float


@dataclass(frozen=True)
class HeatmapPoint:
    lat: float
    lon: float
    weather: list[Weather]  # one per hour, starting at departure
    risk: list[Risk | None]


@dataclass(frozen=True)
class Heatmap:
    departure: datetime
    points: list[HeatmapPoint]
    forecast_failed: bool
    used_backup_weather: bool


def build_heatmap(request: HeatmapRequest) -> Heatmap:
    departure = resolve_departure(request.departure, timezone_at(*request.points[0]), datetime.now(UTC))
    times = [departure + timedelta(hours=hour) for hour in range(HEATMAP_HOURS + 1)]
    grid = load_forecasts(request.points, departure, times[-1])
    points = []
    for lat, lon in request.points:
        weather = [grid.weather_at(lat, lon, time) for time in times]
        risk = [classify(w.wind_mph, w.rain_in_hr, w.snow_in_hr, request.load_lb) for w in weather]
        points.append(HeatmapPoint(lat, lon, weather, risk))
    return Heatmap(departure, points, grid.failed, grid.used_backup)
