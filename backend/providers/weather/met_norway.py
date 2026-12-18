"""MET Norway: worldwide and key-free. Hourly for about 2.5 days, then 6-hourly to day 9.

It gives precipitation as water with a symbol for its type, so snow depth is an
estimate. Sleet counts as snow, the riskier of the two. It has no US gusts.
"""

from datetime import date, datetime
from itertools import pairwise

from django.conf import settings

from core.geometry import Point
from core.weather import HOUR, HourlyForecast
from providers import http

from .base import MM_PER_INCH, SNOW_TO_WATER, WeatherProvider, build_forecast, contact_headers

MPH_PER_METER_PER_SECOND = 2.23694
PERIODS = (("next_1_hours", 1), ("next_6_hours", 6))  # most precise first


class MetNorwayProvider(WeatherProvider):
    name = "met-norway"
    share_degrees = 0.25

    def fetch(self, places: list[Point], first: date, last: date) -> list[HourlyForecast | None]:
        return [self._fetch_one(place) for place in places]

    def _fetch_one(self, place: Point) -> HourlyForecast | None:
        _, body = http.request_json(
            "GET",
            f"{settings.MET_NORWAY_URL}/weatherapi/locationforecast/2.0/compact",
            params={"lat": place[0], "lon": place[1]},
            headers=contact_headers(),
            accept=(200, 203),  # 203 means a newer version of the API exists
            timeout=(5, 10),
            max_wait=2,
        )
        try:
            return _parse(body["properties"]["timeseries"])
        except (KeyError, TypeError, ValueError) as error:
            raise http.ProviderError("Unexpected MET Norway response") from error


def _parse(steps: list[dict]) -> HourlyForecast | None:
    speeds, rain, snow = [], {}, {}
    for step in steps:
        time, data = int(datetime.fromisoformat(step["time"]).timestamp()), step["data"]
        speeds.append((time, data["instant"]["details"]["wind_speed"] * MPH_PER_METER_PER_SECOND))
        for period, hours in PERIODS:
            water_mm = data.get(period, {}).get("details", {}).get("precipitation_amount")
            if water_mm is None:
                continue
            water = water_mm / MM_PER_INCH / hours
            symbol = data[period]["summary"]["symbol_code"]
            frozen = "snow" in symbol or "sleet" in symbol
            for end in range(time + HOUR, time + hours * HOUR + 1, HOUR):
                rain.setdefault(end, 0.0 if frozen else water)
                snow.setdefault(end, water * SNOW_TO_WATER if frozen else 0.0)
            break
    return build_forecast(_every_hour(speeds), {}, rain, snow)


def _every_hour(speeds: list[tuple[int, float]]) -> dict[int, float]:
    """Fill the hours between readings along a straight line."""
    filled = dict(speeds)
    for (start, before), (end, after) in pairwise(speeds):
        for hour in range(start + HOUR, end, HOUR):
            filled[hour] = before + (after - before) * (hour - start) / (end - start)
    return filled
