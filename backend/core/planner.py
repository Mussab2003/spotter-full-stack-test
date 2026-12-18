"""Scores one route: checkpoints, arrival times, weather and miles per risk level."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geometry import Position, RoutePath, owned_miles
from .risk import Risk, classify
from .weather import Weather

WeatherLookup = Callable[[float, float, datetime], Weather]


@dataclass(frozen=True)
class Checkpoint:
    position: Position
    miles: float  # the miles this checkpoint's weather stands for
    eta: datetime
    weather: Weather
    risk: Risk | None


@dataclass(frozen=True)
class RouteReport:
    path: RoutePath
    checkpoints: list[Checkpoint]

    def miles_at(self, level: Risk | None) -> float:
        return sum(c.miles for c in self.checkpoints if c.risk is level)

    @property
    def unknown_miles(self) -> float:
        return self.miles_at(None)

    @property
    def average_risk(self) -> float | None:
        """Mile-weighted mean level (0-4) over the miles with known weather."""
        known = [c for c in self.checkpoints if c.risk is not None]
        miles = sum(c.miles for c in known)
        return sum(c.risk * c.miles for c in known) / miles if miles else None

    @property
    def worst_risk(self) -> Risk | None:
        return max((c.risk for c in self.checkpoints if c.risk is not None), default=None)


def score_route(
    path: RoutePath, departure: datetime, load_lb: float, spacing: float, weather_at: WeatherLookup
) -> RouteReport:
    marks = path.checkpoint_miles(spacing)
    checkpoints = []
    for mark, miles in zip(marks, owned_miles(marks)):
        position = path.at(mark)
        eta = departure + timedelta(hours=position.hours)
        weather = weather_at(position.lat, position.lon, eta)
        risk = classify(weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr, load_lb)
        checkpoints.append(Checkpoint(position, miles, eta, weather, risk))
    return RouteReport(path, checkpoints)
