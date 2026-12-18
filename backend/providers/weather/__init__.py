"""Forecasts from several companies, in order of preference."""

from datetime import UTC, datetime, timedelta

from core.geometry import Point
from core.weather import NO_WEATHER, HourlyForecast, Weather

from .base import WeatherProvider
from .finder import ForecastFinder, snap
from .met_norway import MetNorwayProvider
from .nws import NwsProvider
from .open_meteo import OpenMeteoProvider

__all__ = ["ForecastGrid", "WeatherProvider", "forecast_finder", "load_forecasts"]

# Best first. Each later provider only fills in what the ones before it could not give.
forecast_finder = ForecastFinder([OpenMeteoProvider(), MetNorwayProvider(), NwsProvider()])

FORECAST_DAYS = 16

# Nearby points share one forecast. Very long trips use a wider grid so one
# request stays well inside the free tier's per-minute limit.
FINE_GRID_DEGREES = 0.1
COARSE_GRID_DEGREES = 0.25
MAX_FINE_LOCATIONS = 400


class ForecastGrid:
    """Looks up the weather for a place and time."""

    def __init__(self, degrees: float, forecasts: dict[Point, HourlyForecast], failed: bool, used_backup: bool):
        self._degrees = degrees
        self._forecasts = forecasts
        self.failed = failed  # some places have no forecast from any provider
        self.used_backup = used_backup

    def weather_at(self, lat: float, lon: float, when: datetime) -> Weather:
        forecast = self._forecasts.get(snap((lat, lon), self._degrees))
        return forecast.at(when.timestamp()) if forecast else NO_WEATHER


def load_forecasts(points: list[Point], start: datetime, end: datetime) -> ForecastGrid:
    """Fetch every forecast needed. Failures leave gaps, which score as Unknown."""
    degrees = FINE_GRID_DEGREES
    cells = {snap(p, degrees) for p in points}
    if len(cells) > MAX_FINE_LOCATIONS:
        degrees = COARSE_GRID_DEGREES
        cells = {snap(p, degrees) for p in points}

    first = start.astimezone(UTC).date()
    last_available = datetime.now(UTC).date() + timedelta(days=FORECAST_DAYS - 1)
    # Two spare hours: readings for an hour are stamped at its end.
    last = min((end.astimezone(UTC) + timedelta(hours=2)).date(), last_available)
    if first > last:
        return ForecastGrid(degrees, {}, failed=False, used_backup=False)

    found = forecast_finder.find(cells, first, last)
    return ForecastGrid(degrees, found.forecasts, cells > found.forecasts.keys(), found.used_backup)
