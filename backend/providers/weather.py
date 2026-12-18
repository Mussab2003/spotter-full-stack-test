"""Hourly forecasts from Open-Meteo, fetched in batches and cached."""

import logging
from datetime import UTC, date, datetime, timedelta

from django.conf import settings

from common.cache import SharedCache
from common.threads import map_in_threads
from core.geometry import Point
from core.weather import NO_WEATHER, HourlyForecast, Weather

from .http import ProviderError, request_json

logger = logging.getLogger(__name__)

FORECAST_DAYS = 16
BATCH_SIZE = 100
WORKERS = 4

# Nearby points share one forecast. Very long trips use a wider grid so one
# request stays well inside the free tier's per-minute limit.
FINE_GRID_DEGREES = 0.1
COARSE_GRID_DEGREES = 0.25
MAX_FINE_LOCATIONS = 400

_cache = SharedCache("forecast", seconds=30 * 60)


class ForecastGrid:
    """Looks up the weather for a place and time."""

    def __init__(self, degrees: float, forecasts: dict[Point, HourlyForecast], failed: bool):
        self._degrees = degrees
        self._forecasts = forecasts
        self.failed = failed  # True when some forecasts could not be fetched

    def weather_at(self, lat: float, lon: float, when: datetime) -> Weather:
        forecast = self._forecasts.get(_snap((lat, lon), self._degrees))
        return forecast.at(when.timestamp()) if forecast else NO_WEATHER


def load_forecasts(points: list[Point], start: datetime, end: datetime) -> ForecastGrid:
    """Fetch every forecast needed. Failures leave gaps, which score as Unknown."""
    degrees = FINE_GRID_DEGREES
    cells = {_snap(p, degrees) for p in points}
    if len(cells) > MAX_FINE_LOCATIONS:
        degrees = COARSE_GRID_DEGREES
        cells = {_snap(p, degrees) for p in points}

    first = start.astimezone(UTC).date()
    last_available = datetime.now(UTC).date() + timedelta(days=FORECAST_DAYS - 1)
    # Two spare hours: readings for an hour are stamped at its end.
    last = min((end.astimezone(UTC) + timedelta(hours=2)).date(), last_available)
    if first > last:
        return ForecastGrid(degrees, {}, failed=False)

    found = {
        cell: forecast
        for cell, (cached_first, cached_last, forecast) in _cache.get_many(cells).items()
        if cached_first <= first and cached_last >= last
    }
    missing = sorted(cells - found.keys())

    failed = False
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    for batch, forecasts in zip(batches, map_in_threads(lambda b: _try_fetch(b, first, last), batches, WORKERS)):
        if forecasts is None:
            failed = True
            continue
        fetched = dict(zip(batch, forecasts))
        found |= fetched
        _cache.set_many({cell: (first, last, forecast) for cell, forecast in fetched.items()})
    return ForecastGrid(degrees, found, failed)


def _snap(point: Point, degrees: float) -> Point:
    return tuple(round(round(v / degrees) * degrees, 4) for v in point)


def _try_fetch(cells: list[Point], first: date, last: date) -> list[HourlyForecast] | None:
    try:
        return _fetch(cells, first, last)
    except ProviderError as error:
        logger.warning("Forecasts for %d places failed: %s", len(cells), error)
        return None


def _fetch(cells: list[Point], first: date, last: date) -> list[HourlyForecast]:
    paid_plan = {"apikey": settings.OPEN_METEO_API_KEY} if settings.OPEN_METEO_API_KEY else {}
    _, body = request_json(
        "GET",
        f"{settings.OPEN_METEO_URL}/v1/forecast",
        params={
            **paid_plan,
            "latitude": ",".join(str(lat) for lat, _ in cells),
            "longitude": ",".join(str(lon) for _, lon in cells),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_date": first.isoformat(),
            "end_date": last.isoformat(),
        },
        timeout=(5, 20),
    )
    locations = body if isinstance(body, list) else [body]  # one location is not wrapped
    if len(locations) != len(cells):
        raise ProviderError("Open-Meteo returned the wrong number of locations")
    try:
        return [_parse(location["hourly"]) for location in locations]
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError("Unexpected Open-Meteo response") from error


def _parse(hourly: dict) -> HourlyForecast:
    # Open-Meteo splits rainfall into steady rain and showers; a truck meets both.
    rain = tuple(
        None if steady is None or showers is None else steady + showers
        for steady, showers in zip(hourly["rain"], hourly["showers"])
    )
    return HourlyForecast(
        start=hourly["time"][0],
        wind_mph=tuple(hourly["wind_speed_10m"]),
        gust_mph=tuple(hourly["wind_gusts_10m"]),
        rain_in=rain,
        snow_in=tuple(hourly["snowfall"]),
    )
