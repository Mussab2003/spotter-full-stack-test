from datetime import UTC, datetime, timedelta

import pytest

from core.weather import HOUR, HourlyForecast
from providers import http, weather
from providers.http import ProviderError, ProviderUnavailableError
from providers.pauses import PAUSE_SECONDS
from providers.weather.base import WeatherProvider
from providers.weather.finder import ForecastFinder
from providers.weather.met_norway import MetNorwayProvider
from providers.weather.nws import NwsProvider
from providers.weather.open_meteo import OpenMeteoProvider
from tests.test_routing import CHICAGO, reply

NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
START = int(NOW.timestamp())
TODAY = NOW.date()


def open_meteo_replies(url, kwargs):
    """Wind 12 mph and 0.3 in/hr of rain everywhere; every other service is down."""
    if "open-meteo" not in url:
        raise ProviderUnavailableError("down")
    params = kwargs["params"]
    first = datetime.fromisoformat(params["start_date"]).replace(tzinfo=UTC)
    days = (datetime.fromisoformat(params["end_date"]).replace(tzinfo=UTC) - first).days + 1
    hours = days * 24
    place = {
        "hourly": {
            "time": [int(first.timestamp()) + HOUR * i for i in range(hours)],
            "wind_speed_10m": [12.0] * hours,
            "wind_gusts_10m": [20.0] * hours,
            "rain": [0.1] * hours,
            "showers": [0.2] * hours,
            "snowfall": [0.0] * hours,
        }
    }
    count = len(params["latitude"].split(","))
    return 200, place if count == 1 else [place] * count


# --- Choosing a provider


class FakeProvider(WeatherProvider):
    def __init__(self, name, wind=10.0, error=None, only=None, batch_size=1):
        self.name, self.wind, self.error, self.only, self.batch_size = name, wind, error, only, batch_size
        self.asked = []

    def fetch(self, places, first, last):
        self.asked += places
        if self.error:
            raise self.error
        forecast = HourlyForecast(START, (self.wind,) * 3, (None,) * 3, (0.0,) * 3, (0.0,) * 3)
        return [forecast if self.only is None or place in self.only else None for place in places]


PLACES = {(40.0, -100.0), (41.0, -100.0), (42.0, -100.0)}


def winds(found):
    return {place: forecast.wind_mph[0] for place, forecast in found.forecasts.items()}


def test_a_provider_must_implement_fetch():
    class Incomplete(WeatherProvider):
        name = "incomplete"

    with pytest.raises(TypeError):
        Incomplete()


def test_the_first_working_provider_is_used_and_cached():
    first, second = FakeProvider("first"), FakeProvider("second")
    finder = ForecastFinder([first, second])
    for _ in range(2):
        found = finder.find(PLACES, TODAY, TODAY)
        assert found.forecasts.keys() == PLACES and not found.used_backup
    assert len(first.asked) == 3 and not second.asked


@pytest.mark.parametrize("error", [ProviderError("bad reply"), ProviderUnavailableError("HTTP 429")])
def test_any_failure_moves_to_the_next_provider(error):
    finder = ForecastFinder(
        [FakeProvider("a", error=error), FakeProvider("b", error=error), FakeProvider("c", wind=30)]
    )
    for _ in range(2):  # the second answer comes from the cache and still says so
        found = finder.find(PLACES, TODAY, TODAY)
        assert set(winds(found).values()) == {30} and found.used_backup


def test_a_backup_only_fills_the_gaps():
    covered = {(40.0, -100.0), (41.0, -100.0)}
    backup = FakeProvider("backup", wind=30)
    found = ForecastFinder([FakeProvider("main", only=covered), backup]).find(PLACES, TODAY, TODAY)
    assert winds(found) == {(40.0, -100.0): 10, (41.0, -100.0): 10, (42.0, -100.0): 30}
    assert backup.asked == [(42.0, -100.0)]


def test_places_nobody_covers_are_left_out():
    found = ForecastFinder([FakeProvider("a", only=()), FakeProvider("b", only=())]).find(PLACES, TODAY, TODAY)
    assert not found.forecasts and not found.used_backup


def test_a_service_that_is_down_is_not_asked_for_every_place():
    down = FakeProvider("down", error=ProviderUnavailableError("down"))
    many = {(round(30 + i * 0.1, 1), -100.0) for i in range(200)}
    found = ForecastFinder([down, FakeProvider("backup")]).find(many, TODAY, TODAY)
    assert len(found.forecasts) == 200
    assert len(down.asked) <= down.workers


def test_an_unavailable_provider_rests_and_then_returns(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("time.monotonic", lambda: now[0])
    main, backup = FakeProvider("main", error=ProviderUnavailableError("HTTP 429")), FakeProvider("backup")
    finder = ForecastFinder([main, backup])
    finder.find({(40.0, -100.0)}, TODAY, TODAY)
    finder.find({(41.0, -100.0)}, TODAY, TODAY)
    assert main.asked == [(40.0, -100.0)]
    main.error = None
    now[0] += PAUSE_SECONDS
    assert not finder.find({(42.0, -100.0)}, TODAY, TODAY).used_backup


def test_nearby_places_share_one_request_when_the_provider_asks_for_it():
    provider = FakeProvider("coarse")
    provider.share_degrees = 0.25
    near = {(40.0, -100.0), (40.1, -100.1), (41.0, -100.0)}
    assert ForecastFinder([provider]).find(near, TODAY, TODAY).forecasts.keys() == near
    assert sorted(provider.asked) == [(40.0, -100.0), (41.0, -100.0)]


# --- Open-Meteo, and the grid


def test_open_meteo_adds_showers_to_rain(monkeypatch):
    calls = reply(monkeypatch, open_meteo_replies)
    for _ in range(2):
        grid = weather.load_forecasts([CHICAGO], NOW, NOW + timedelta(hours=5))
        assert grid.weather_at(*CHICAGO, NOW).rain_in_hr == 0.3
        assert not grid.failed and not grid.used_backup
    assert len(calls) == 1


def test_open_meteo_batches_and_shares_nearby_points(monkeypatch):
    calls = reply(monkeypatch, open_meteo_replies)
    points = [(30 + i * 0.1, -100.0) for i in range(150)] + [(30.01, -100.01)]
    weather.load_forecasts(points, NOW, NOW)
    assert sorted(len(kw["params"]["latitude"].split(",")) for _, kw in calls) == [50, 100]


def test_one_failed_batch_leaves_the_rest_usable(monkeypatch):
    def handler(url, kwargs):
        if "open-meteo" in url and len(kwargs["params"]["latitude"].split(",")) == 50:
            raise ProviderError("bad reply")
        return open_meteo_replies(url, kwargs)

    reply(monkeypatch, handler)
    grid = weather.load_forecasts([(30 + i * 0.1, -100.0) for i in range(150)], NOW, NOW)
    assert grid.failed
    assert grid.weather_at(30, -100, NOW).wind_mph == 12
    assert grid.weather_at(44.9, -100, NOW).wind_mph is None


def test_a_mismatched_open_meteo_reply_is_an_error(monkeypatch):
    reply(monkeypatch, lambda url, kw: (200, [{}, {}]))
    with pytest.raises(ProviderError):
        OpenMeteoProvider().fetch([CHICAGO], TODAY, TODAY)


def test_dates_past_the_forecast_are_not_requested(monkeypatch):
    calls = reply(monkeypatch, open_meteo_replies)
    later = NOW + timedelta(days=30)
    grid = weather.load_forecasts([CHICAGO], later, later)
    assert not calls and not grid.failed
    assert grid.weather_at(*CHICAGO, later).wind_mph is None


# --- MET Norway


def met_step(hours_ahead, wind, **periods):
    data = {"instant": {"details": {"wind_speed": wind}}}
    for period, (symbol, millimeters) in periods.items():
        data[period] = {"summary": {"symbol_code": symbol}, "details": {"precipitation_amount": millimeters}}
    return {"time": (NOW + timedelta(hours=hours_ahead)).isoformat().replace("+00:00", "Z"), "data": data}


def test_met_norway_units_snow_and_six_hour_steps(monkeypatch):
    steps = [
        met_step(0, 10, next_1_hours=("rain", 2.54), next_6_hours=("rain", 99)),
        met_step(1, 10, next_1_hours=("heavysnow", 2.54)),
        met_step(2, 10, next_6_hours=("lightsleet", 15.24)),
        met_step(8, 22),
    ]
    reply(monkeypatch, lambda url, kw: (200, {"properties": {"timeseries": steps}}))
    [forecast] = MetNorwayProvider().fetch([CHICAGO], TODAY, TODAY)

    rainy, snowy, sleety = (forecast.at(START + h * HOUR) for h in (0, 1, 5))
    assert (rainy.wind_mph, rainy.rain_in_hr, rainy.snow_in_hr, rainy.gust_mph) == (22.4, 0.1, 0, None)
    assert (snowy.rain_in_hr, snowy.snow_in_hr) == (0, 1.0)
    assert (sleety.rain_in_hr, sleety.snow_in_hr) == (0, 1.0)  # 0.6 in of water over 6 hours
    assert sleety.wind_mph == pytest.approx(16 * 2.23694, abs=0.05)  # halfway from 10 to 22 m/s
    after = forecast.at(START + 8 * HOUR)
    assert after.wind_mph is not None and after.rain_in_hr is None  # no precipitation reading: unknown


# --- US National Weather Service


def nws_layer(unit, *entries):
    values = [
        {"validTime": f"{(NOW + timedelta(hours=start)).isoformat()}/{duration}", "value": value}
        for start, duration, value in entries
    ]
    return {"uom": f"wmoUnit:{unit}", "values": values}


def nws_layers(**changes):
    layers = {
        "windSpeed": nws_layer("km_h-1", (0, "PT2H", 40.2336), (2, "P1DT4H", 80.4672)),
        "windGust": nws_layer("km_h-1", (0, "PT1H", 64.37376)),
        "quantitativePrecipitation": nws_layer("mm", (0, "PT6H", 30.48), (6, "PT6H", 30.48), (12, "PT6H", None)),
        "snowfallAmount": nws_layer("mm", (0, "PT6H", 0), (6, "PT6H", 304.8)),
    }
    return {**layers, **changes}


def nws_replies(layers):
    def handler(url, kwargs):
        if "/points/" in url:
            return 200, {"properties": {"gridId": "LOT", "gridX": 75, "gridY": 73}}
        assert url.endswith("/gridpoints/LOT/75,73")
        return 200, {"properties": layers}

    return handler


def test_nws_units_and_periods(monkeypatch):
    calls = reply(monkeypatch, nws_replies(nws_layers()))
    [forecast] = NwsProvider().fetch([CHICAGO], TODAY, TODAY)
    rainy, snowy, later = (forecast.at(START + h * HOUR) for h in (0, 7, 13))
    assert (rainy.wind_mph, rainy.gust_mph, rainy.rain_in_hr, rainy.snow_in_hr) == (25, 40, 0.2, 0)
    assert (snowy.wind_mph, snowy.rain_in_hr, snowy.snow_in_hr) == (50, 0, 2.0)  # the water was all snow
    assert later.wind_mph == 50 and later.rain_in_hr is None and later.snow_in_hr is None
    NwsProvider().fetch([CHICAGO], TODAY, TODAY)
    assert len(calls) == 3  # the grid square is looked up once


def test_nws_has_no_forecast_outside_the_us(monkeypatch):
    reply(monkeypatch, lambda url, kw: (404, {}))
    assert NwsProvider().fetch([(51.5, -0.1)], TODAY, TODAY) == [None]


def test_nws_rejects_units_it_does_not_know(monkeypatch):
    reply(monkeypatch, nws_replies(nws_layers(windSpeed=nws_layer("m_s-1", (0, "PT1H", 10)))))
    with pytest.raises(ProviderError):
        NwsProvider().fetch([CHICAGO], TODAY, TODAY)


@pytest.mark.parametrize("provider", [OpenMeteoProvider(), MetNorwayProvider(), NwsProvider()])
@pytest.mark.parametrize("body", [{}, {"properties": None}, {"properties": {}}])
def test_an_unexpected_reply_is_a_provider_error(monkeypatch, provider, body):
    reply(monkeypatch, lambda url, kw: (200, body))
    with pytest.raises(ProviderError):
        provider.fetch([CHICAGO], TODAY, TODAY)


def test_the_contact_is_sent_only_to_services_that_ask_for_it(monkeypatch, settings):
    settings.WEATHER_CONTACT = "ops@example.com"
    sent = {}

    class Reply:
        status_code, headers, text = 500, {}, ""

    def fake(method, url, headers, **kwargs):
        sent[url.split("/")[2]] = headers["User-Agent"]
        return Reply()

    monkeypatch.setattr(http.requests, "request", fake)
    weather.load_forecasts([CHICAGO], NOW, NOW)
    assert {host: "ops@example.com" in agent for host, agent in sent.items()} == {
        "api.open-meteo.com": False,
        "api.met.no": True,
        "api.weather.gov": True,
    }
