"""Open-Meteo: hourly forecasts for 16 days worldwide, 100 places per request."""

from datetime import date

from django.conf import settings

from core.geometry import Point
from core.weather import HourlyForecast
from providers import http

from .base import WeatherProvider


class OpenMeteoProvider(WeatherProvider):
    name = "open-meteo"
    batch_size = 100
    workers = 4

    def fetch(self, places: list[Point], first: date, last: date) -> list[HourlyForecast | None]:
        paid_plan = {"apikey": settings.OPEN_METEO_API_KEY} if settings.OPEN_METEO_API_KEY else {}
        _, body = http.request_json(
            "GET",
            f"{settings.OPEN_METEO_URL}/v1/forecast",
            params={
                **paid_plan,
                "latitude": ",".join(str(lat) for lat, _ in places),
                "longitude": ",".join(str(lon) for _, lon in places),
                "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timeformat": "unixtime",
                "timezone": "GMT",
                "start_date": first.isoformat(),
                "end_date": last.isoformat(),
            },
            timeout=(5, 20),
            max_wait=5,  # a backup is quicker than a longer wait
        )
        locations = body if isinstance(body, list) else [body]  # one location is not wrapped
        if len(locations) != len(places):
            raise http.ProviderError("Open-Meteo returned the wrong number of locations")
        try:
            return [_parse(location["hourly"]) for location in locations]
        except (KeyError, IndexError, TypeError) as error:
            raise http.ProviderError("Unexpected Open-Meteo response") from error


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
