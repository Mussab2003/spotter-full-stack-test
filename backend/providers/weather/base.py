"""What every weather provider must offer.

To add a company: subclass `WeatherProvider` in its own module, then add it to
the list in `providers/weather/__init__.py`.
"""

from abc import ABC, abstractmethod
from datetime import date

from django.conf import settings

from core.geometry import Point
from core.weather import HOUR, HourlyForecast
from providers.http import USER_AGENT

MM_PER_INCH = 25.4
SNOW_TO_WATER = 10  # inches of snow from one inch of water, the usual estimate

Readings = dict[int, float]  # Unix time on the hour -> value


class WeatherProvider(ABC):
    """One company's forecast API."""

    name: str
    batch_size = 1  # places per request
    workers = 8  # requests at once
    # Places this close share a forecast, for services that answer one place per request.
    share_degrees: float | None = None

    @abstractmethod
    def fetch(self, places: list[Point], first: date, last: date) -> list[HourlyForecast | None]:
        """Return one forecast per place, in order, covering the UTC dates where it can.

        Return None for a place the service does not cover. Raise ProviderError
        for any failure, so that the next provider is tried.
        """


def contact_headers() -> dict[str, str]:
    """Some free services ask apps to say who runs them, instead of using a key."""
    contact = settings.WEATHER_CONTACT
    return {"User-Agent": f"{USER_AGENT} ({contact})" if contact else USER_AGENT}


def build_forecast(wind: Readings, gust: Readings, rain: Readings, snow: Readings) -> HourlyForecast | None:
    """Line up separate readings by hour. Hours without a reading stay missing."""
    if not wind:
        return None
    hours = range(min(wind), max(wind) + HOUR, HOUR)
    wind_mph, gust_mph, rain_in, snow_in = (tuple(r.get(h) for h in hours) for r in (wind, gust, rain, snow))
    return HourlyForecast(hours.start, wind_mph, gust_mph, rain_in, snow_in)
