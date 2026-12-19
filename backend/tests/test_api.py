from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.test import Client

from providers.http import NoRouteError, PlaceNotFoundError, ProviderError, ProviderUnavailableError
from tests.test_routing import CHICAGO, NEW_YORK, reply, valhalla_replies
from tests.test_weather_providers import met_step, open_meteo_replies
from trips import services
from trips.exceptions import InvalidTrip
from trips.services import resolve_departure


def body(**changes):
    trip = {
        "origin": {"lat": CHICAGO[0], "lon": CHICAGO[1]},
        "destination": {"lat": NEW_YORK[0], "lon": NEW_YORK[1]},
        "departure": (datetime.now(UTC) + timedelta(hours=3)).isoformat(),
        "load_lb": 38000,
        "checkpoint_miles": 50,
    }
    return {**trip, **changes}


def post(endpoint="plan", **changes):
    return Client().post(f"/api/v1/trips/{endpoint}", body(**changes), content_type="application/json")


def post_heatmap(plan, **changes):
    """Asks for the heatmap as the frontend does, with values from the plan."""
    body = {"points": plan["heatmap_points"], "departure": plan["departure"]["time"], "load_lb": plan["load_lb"]}
    return Client().post("/api/v1/trips/heatmap", {**body, **changes}, content_type="application/json")


def with_weather(weather_replies):
    """Routes from a saved reply, and weather from the given function."""
    return lambda url, kwargs: (valhalla_replies if "valhalla" in url else weather_replies)(url, kwargs)


@pytest.fixture
def online(monkeypatch):
    return reply(monkeypatch, with_weather(open_meteo_replies))


def test_plan(online):
    response = post()
    assert response.status_code == 200
    data = response.json()
    best = data["routes"][0]
    assert data["recommendation"]["route_id"] == best["id"]
    assert data["recommendation"]["can_travel"] is True
    assert [r["rank"] for r in data["routes"]] == [1, 2]
    assert best["miles_by_risk"]["high"] == pytest.approx(best["distance_miles"], abs=1)  # 0.3 in/hr everywhere
    assert best["checkpoints"][0]["eta"]["zone"] == "America/Chicago"
    assert best["checkpoints"][-1]["eta"] == best["arrival"]
    assert best["arrival"]["zone"] == "America/New_York"
    assert best["checkpoints"][-1]["mile"] == best["distance_miles"]


def test_heatmap_has_every_hour(online):
    plan = post().json()
    data = post_heatmap(plan).json()
    assert data["start"] == plan["departure"]
    assert data["hours"] == list(range(49))
    assert len(data["points"]) > 50
    assert all(len(p[k]) == 49 for p in data["points"] for k in ("wind_mph", "risk_level"))
    assert {level for p in data["points"] for level in p["risk_level"]} == {2}


def test_heatmap_reuses_the_plans_forecasts(online):
    def locations():
        return sum(len(kw["params"]["latitude"].split(",")) for url, kw in online if "open-meteo" in url)

    plan = post(checkpoint_miles=10).json()
    planned = locations()
    calls = len(online)
    points = len(post_heatmap(plan).json()["points"])
    assert locations() - planned < points * 0.8
    assert not any("valhalla" in url for url, _ in online[calls:])  # it needs no routes


@pytest.mark.parametrize(
    "field, value",
    [
        ("points", []),
        ("points", None),
        ("points", [[41.9]]),
        ("points", [[95, 0]]),
        ("points", [[41.9, "x"]]),
        ("points", [[41.9, -87.6]] * 451),
        ("departure", "2020-01-01T00:00"),
        ("load_lb", 0),
    ],
)
def test_bad_heatmap_input_names_the_field(online, field, value):
    plan = {"heatmap_points": [[41.9, -87.6]], "departure": {"time": body()["departure"]}, "load_lb": 1}
    response = post_heatmap(plan, **{field: value})
    assert response.status_code == 400 and response.json()["error"]["field"] == field


def test_no_forecast_means_no_recommendation(online):
    data = post(departure=(datetime.now(UTC) + timedelta(days=60)).isoformat()).json()
    assert data["recommendation"]["route_id"] is None
    assert data["recommendation"]["can_travel"] is None
    assert data["routes"][0]["checkpoints"][0]["risk"] == "Unknown"
    assert any("16-day" in w for w in data["warnings"])


def test_weather_outage_still_returns_routes(monkeypatch):
    def down(url, kwargs):
        raise ProviderUnavailableError("down")

    reply(monkeypatch, with_weather(down))
    data = post().json()
    assert len(data["routes"]) == 2 and data["recommendation"]["route_id"] is None
    assert any("could not be loaded" in w for w in data["warnings"])


def test_a_backup_weather_service_is_announced(monkeypatch):
    def only_met_norway(url, kwargs):
        if "met.no" not in url:
            raise ProviderUnavailableError("down")
        steps = [met_step(hour, 18, next_1_hours=("rain", 0)) for hour in range(80)]
        return 200, {"properties": {"timeseries": steps}}

    reply(monkeypatch, with_weather(only_met_norway))
    plan = post().json()
    heatmap = post_heatmap(plan).json()
    assert plan["recommendation"]["route_id"] and plan["routes"][0]["average_risk"] == 2  # 40 mph with 38,000 lb
    assert all(any("backup" in w for w in data["warnings"]) for data in (plan, heatmap))


def test_overweight_load_warns(online):
    assert any("80,000" in w for w in post(load_lb=80_001).json()["warnings"])


@pytest.mark.parametrize(
    "field, value",
    [
        ("origin", ""),
        ("origin", None),
        ("origin", {"lat": 95, "lon": 0}),
        ("destination", {"lat": CHICAGO[0], "lon": CHICAGO[1]}),
        ("departure", "tomorrow"),
        ("departure", None),
        ("departure", "2020-01-01T00:00"),
        ("departure", "0001-01-01T00:00+14:00"),
        ("departure", "9999-12-31T23:00"),
        ("load_lb", 0),
        ("load_lb", 10**400),
        ("load_lb", -5),
        ("load_lb", "38000"),
        ("load_lb", True),
        ("checkpoint_miles", 30),
        ("checkpoint_miles", []),
    ],
)
def test_bad_input_names_the_field(online, field, value):
    response = post(**{field: value})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["field"] == field and "{{" not in error["message"]


@pytest.mark.parametrize("raw", ["{oops", "[]", "null", b"\xff"])
def test_malformed_bodies(raw):
    assert Client().post("/api/v1/trips/plan", raw, content_type="application/json").status_code == 400


def test_get_is_not_allowed():
    assert Client().get("/api/v1/trips/plan").status_code == 405


@pytest.mark.parametrize("error, status", [(NoRouteError(), 422), (ProviderError(), 502)])
def test_routing_failures(monkeypatch, error, status):
    def fail(*_):
        raise error

    monkeypatch.setattr(services, "find_routes", fail)
    assert post().status_code == status


def test_unknown_place(monkeypatch):
    def fail(text):
        raise PlaceNotFoundError(text)

    monkeypatch.setattr(services, "geocode", fail)
    response = post(origin="Nowhereville")
    assert response.status_code == 400 and response.json()["error"]["field"] == "origin"


def test_departure_is_local_to_the_origin():
    now = datetime(2026, 12, 19, tzinfo=UTC)
    zone = ZoneInfo("America/Denver")
    assert resolve_departure(datetime(2026, 12, 19, 6), zone, now) == datetime(2026, 12, 19, 13, tzinfo=UTC)
    assert resolve_departure(now - timedelta(minutes=30), zone, now)  # inside the grace period
    with pytest.raises(InvalidTrip):
        resolve_departure(now - timedelta(hours=2), zone, now)
