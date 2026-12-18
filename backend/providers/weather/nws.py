"""US National Weather Service: the official US forecast for 7 days, key-free.

Rain and snow come as totals, usually for 6 hours, so they are spread evenly.
Its precipitation includes melted snow, which is taken out to leave the rain.
"""

import re
from collections.abc import Iterator
from datetime import date, datetime

from django.conf import settings

from common.cache import SharedCache
from core.geometry import Point
from core.weather import HOUR, HourlyForecast
from providers import http

from .base import MM_PER_INCH, SNOW_TO_WATER, WeatherProvider, build_forecast, contact_headers

KM_PER_MILE = 1.609344
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(\d+)H)?")
UNITS = {
    "windSpeed": "wmoUnit:km_h-1",
    "windGust": "wmoUnit:km_h-1",
    "quantitativePrecipitation": "wmoUnit:mm",
    "snowfallAmount": "wmoUnit:mm",
}

# Which forecast grid square a place is in hardly ever changes.
_squares = SharedCache("nws-square", seconds=24 * 3600)


class NwsProvider(WeatherProvider):
    name = "nws"
    share_degrees = 0.25

    def fetch(self, places: list[Point], first: date, last: date) -> list[HourlyForecast | None]:
        return [self._fetch_one(place) for place in places]

    def _fetch_one(self, place: Point) -> HourlyForecast | None:
        square = _squares.get(place)
        if square is None:
            found = self._get(f"/points/{place[0]},{place[1]}")
            if found is None:
                return None  # outside the US
            try:
                square = "/gridpoints/{gridId}/{gridX},{gridY}".format(**found["properties"])
            except (KeyError, TypeError) as error:
                raise http.ProviderError("Unexpected NWS response") from error
            _squares.set(place, square)
        body = self._get(square)
        if body is None:
            return None
        try:
            return _parse(body["properties"])
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise http.ProviderError("Unexpected NWS response") from error

    def _get(self, path: str) -> dict | None:
        status, body = http.request_json(
            "GET",
            settings.NWS_URL + path,
            headers=contact_headers(),
            accept=(200, 404),
            timeout=(5, 10),
            max_wait=2,
        )
        return body if status == 200 else None


def _parse(layers: dict) -> HourlyForecast | None:
    for name, unit in UNITS.items():
        if layers[name]["values"] and layers[name]["uom"] != unit:
            raise ValueError(f"{name} is in {layers[name]['uom']}")

    wind = {start: kmh / KM_PER_MILE for start, _, kmh in _by_hour(layers["windSpeed"])}
    # Gusts, rain and snow are stored at the end of the hour they describe.
    gust = {start + HOUR: kmh / KM_PER_MILE for start, _, kmh in _by_hour(layers["windGust"])}
    water = {
        start + HOUR: mm / hours / MM_PER_INCH for start, hours, mm in _by_hour(layers["quantitativePrecipitation"])
    }
    snow = {start + HOUR: mm / hours / MM_PER_INCH for start, hours, mm in _by_hour(layers["snowfallAmount"])}
    rain = {hour: max(0.0, inches - snow.get(hour, 0.0) / SNOW_TO_WATER) for hour, inches in water.items()}
    return build_forecast(wind, gust, rain, snow)


def _by_hour(layer: dict) -> Iterator[tuple[int, int, float]]:
    """Yield (start of hour, hours in the whole period, value for the whole period)."""
    for entry in layer["values"]:
        if entry["value"] is None:
            continue
        start_text, duration = entry["validTime"].split("/")
        days, hours = (int(part or 0) for part in DURATION.fullmatch(duration).groups())
        total = days * 24 + hours
        start = int(datetime.fromisoformat(start_text).timestamp())
        for i in range(total):
            yield start + i * HOUR, total, entry["value"]
