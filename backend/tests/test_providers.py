from datetime import UTC, datetime, timedelta

import pytest

from providers import geocoding, weather
from providers.http import PlaceNotFoundError, ProviderError
from tests.test_routing import CHICAGO


def reply(monkeypatch, module, handler):
    calls = []

    def fake(method, url, **kwargs):
        calls.append((url, kwargs))
        return handler(url, kwargs)

    monkeypatch.setattr(module, "request_json", fake)
    return calls


def meteo(url, kwargs):
    params = kwargs["params"]
    first = datetime.fromisoformat(params["start_date"]).replace(tzinfo=UTC)
    days = (datetime.fromisoformat(params["end_date"]).replace(tzinfo=UTC) - first).days + 1
    hours = days * 24
    place = {
        "hourly": {
            "time": [int(first.timestamp()) + 3600 * i for i in range(hours)],
            "wind_speed_10m": [12.0] * hours,
            "wind_gusts_10m": [20.0] * hours,
            "rain": [0.1] * hours,
            "showers": [0.2] * hours,
            "snowfall": [0.0] * hours,
        }
    }
    count = len(params["latitude"].split(","))
    return 200, place if count == 1 else [place] * count


def test_weather_adds_showers_and_caches(monkeypatch):
    calls = reply(monkeypatch, weather, meteo)
    now = datetime.now(UTC)
    for _ in range(2):
        grid = weather.load_forecasts([CHICAGO], now, now + timedelta(hours=5))
        assert grid.weather_at(*CHICAGO, now).rain_in_hr == 0.3
    assert len(calls) == 1


def test_weather_batches_and_shares_nearby_points(monkeypatch):
    calls = reply(monkeypatch, weather, meteo)
    now = datetime.now(UTC)
    points = [(30 + i * 0.1, -100.0) for i in range(150)] + [(30.01, -100.01)]
    weather.load_forecasts(points, now, now)
    assert sorted(len(kw["params"]["latitude"].split(",")) for _, kw in calls) == [50, 100]


def test_one_failed_batch_leaves_the_rest_usable(monkeypatch):
    def handler(url, kwargs):
        if len(kwargs["params"]["latitude"].split(",")) == 50:
            raise ProviderError("down")
        return meteo(url, kwargs)

    reply(monkeypatch, weather, handler)
    now = datetime.now(UTC)
    grid = weather.load_forecasts([(30 + i * 0.1, -100.0) for i in range(150)], now, now)
    assert grid.failed
    assert grid.weather_at(30, -100, now).wind_mph == 12
    assert grid.weather_at(44.9, -100, now).wind_mph is None


def test_weather_past_the_forecast_is_not_requested(monkeypatch):
    calls = reply(monkeypatch, weather, meteo)
    later = datetime.now(UTC) + timedelta(days=30)
    grid = weather.load_forecasts([CHICAGO], later, later)
    assert not calls and not grid.failed
    assert grid.weather_at(*CHICAGO, later).wind_mph is None


def test_geocoder_without_a_match(monkeypatch):
    reply(monkeypatch, geocoding, lambda url, kw: (200, {"features": []}))
    with pytest.raises(PlaceNotFoundError):
        geocoding.geocode("zzzz")
