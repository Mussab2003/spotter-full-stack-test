"""Hourly forecasts, and the weather at an exact moment."""

import math
from dataclasses import dataclass

HOUR = 3600


@dataclass(frozen=True)
class Weather:
    wind_mph: float | None = None
    gust_mph: float | None = None
    rain_in_hr: float | None = None
    snow_in_hr: float | None = None


NO_WEATHER = Weather()


@dataclass(frozen=True)
class HourlyForecast:
    """Consecutive hourly values starting at `start` (Unix seconds, on the hour).

    Wind is an instant reading on the hour. Rain, snow and gusts describe the
    hour that *ends* at their timestamp, which is how Open-Meteo reports them.
    """

    start: int
    wind_mph: tuple[float | None, ...]
    gust_mph: tuple[float | None, ...]
    rain_in: tuple[float | None, ...]
    snow_in: tuple[float | None, ...]

    def at(self, timestamp: float) -> Weather:
        offset = (timestamp - self.start) / HOUR
        hour = math.floor(offset)
        # Rounded to the precision we show, so a level always matches its number.
        return Weather(
            wind_mph=_round(self._interpolate_wind(hour, offset - hour), 1),
            gust_mph=_round(_get(self.gust_mph, hour + 1), 1),
            rain_in_hr=_round(_get(self.rain_in, hour + 1), 3),
            snow_in_hr=_round(_get(self.snow_in, hour + 1), 3),
        )

    def _interpolate_wind(self, hour: int, fraction: float) -> float | None:
        before = _get(self.wind_mph, hour)
        if fraction == 0 or before is None:
            return before
        after = _get(self.wind_mph, hour + 1)
        return None if after is None else before + (after - before) * fraction


def _get(values, index):
    return values[index] if 0 <= index < len(values) else None


def _round(value, digits):
    return None if value is None else round(value, digits)
