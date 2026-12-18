"""Everything around the trip logic: the contract, errors, limits, headers, cache and logs."""

import logging
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import fakeredis
import pytest
import redis
from django.conf import settings as django_settings
from django.core.cache.backends.redis import RedisCache
from django.test import Client
from rest_framework import serializers, throttling

from common import cache as cache_module
from common.cache import SharedCache
from common.limits import ClientRateThrottle
from common.middleware import RequestIdFilter
from common.threads import map_in_threads
from providers.routing import RouteFinder
from tests.test_api import body, online, post  # noqa: F401 - online is a fixture
from tests.test_routing import FakeProvider, request
from trips import views
from trips.exceptions import InvalidTrip
from trips.serializers import HeatmapSerializer, PlanSerializer

PLAN = "/api/v1/trips/plan"


# --- Contract


def assert_matches(field, data, where="response"):
    """The documented fields are exactly the returned ones, at every depth."""
    if isinstance(field, serializers.ListSerializer):
        assert data, f"{where} is empty, so nothing was compared"
        for item in data:
            assert_matches(field.child, item, where)
    elif isinstance(field, serializers.Serializer):
        assert set(data) == set(field.fields), where
        for name, child in field.fields.items():
            assert_matches(child, data[name], f"{where}.{name}")
    else:
        field.run_validation(data)


def test_responses_match_the_documentation(online):  # noqa: F811
    assert_matches(PlanSerializer(), post().json())
    assert_matches(HeatmapSerializer(), post("heatmap").json())


def test_documentation_is_served():
    assert Client().get("/api/docs").status_code == 200
    schema = Client().get("/api/schema")
    assert schema.status_code == 200 and PLAN.encode() in schema.content


# --- Errors


def test_an_unknown_address_is_a_json_error():
    response = Client().get("/nope")
    assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"


def test_a_bug_gives_a_json_500_without_details(monkeypatch, caplog):
    def broken(_):
        raise RuntimeError("internal detail")

    monkeypatch.setattr(views, "plan_trip", broken)
    response = post()
    assert response.status_code == 500 and response.json()["error"]["code"] == "internal_error"
    assert "internal detail" not in response.content.decode()
    assert "internal detail" in caplog.text


@pytest.mark.parametrize("field", ["origin", "destination", "departure", "load_lb"])
def test_a_missing_field_is_named(field):
    trip = body()
    del trip[field]
    response = Client().post(PLAN, trip, content_type="application/json")
    assert response.status_code == 400 and response.json()["error"]["field"] == field


def test_a_large_body_is_refused():
    response = Client().post(PLAN, b" " * 20_000, content_type="application/json")
    assert response.status_code == 413 and response.json()["error"]["code"] == "body_too_large"


# --- Protection


def test_clients_are_rate_limited(monkeypatch):
    monkeypatch.setattr(ClientRateThrottle, "THROTTLE_RATES", {"client": "2/min"})

    def attempt(**headers):
        return Client().post(PLAN, "{}", content_type="application/json", **headers)

    assert [attempt().status_code for _ in range(3)] == [400, 400, 429]
    limited = attempt()
    assert limited.json()["error"]["code"] == "rate_limited" and int(limited["Retry-After"]) > 0
    # A made-up forwarded address must not get around the limit.
    assert attempt(HTTP_X_FORWARDED_FOR="9.9.9.9").status_code == 429
    assert attempt(REMOTE_ADDR="9.9.9.9").status_code == 400


def test_only_allowed_origins_get_cors_headers():
    for origin, allowed in (("https://app.example", True), ("https://evil.example", False)):
        response = Client().options(PLAN, HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
        assert ("Access-Control-Allow-Origin" in response.headers) is allowed


@pytest.mark.parametrize(
    "name, value",
    [("DJANGO_SECRET_KEY", ""), ("DJANGO_DEBUG", "maybe"), ("TRUSTED_PROXIES", "-1")],
)
def test_bad_configuration_stops_startup(name, value):
    result = subprocess.run(
        [sys.executable, "-c", "import config.settings"],
        env={**os.environ, name: value},
        cwd=django_settings.BASE_DIR,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and name in result.stderr


# --- Health and logs


def test_health_skips_the_host_check_and_https_redirect(settings):
    settings.SECURE_SSL_REDIRECT = True
    assert Client().get("/health", HTTP_HOST="10.0.0.7").json() == {"status": "ok"}
    assert Client().get("/api/docs").status_code == 301


def test_request_ids_are_kept_only_when_safe():
    assert Client().get("/health", HTTP_X_REQUEST_ID="abc-12345")["X-Request-ID"] == "abc-12345"
    assert len(Client().get("/health", HTTP_X_REQUEST_ID="forged line")["X-Request-ID"]) == 32


def test_logs_from_threads_carry_the_request_id(monkeypatch):
    def tag(_):
        record = logging.LogRecord("x", logging.INFO, "", 0, "", None, None)
        RequestIdFilter().filter(record)
        return record.request_id

    seen = []

    def spy(_):
        seen.extend(map_in_threads(tag, range(2), workers=2))
        raise InvalidTrip("stop", "origin")

    monkeypatch.setattr(views, "plan_trip", spy)
    Client().post(PLAN, body(), content_type="application/json", HTTP_X_REQUEST_ID="abc-12345")
    assert seen == ["abc-12345"] * 2


# --- Shared cache


def redis_backend(server):
    """Django's real Redis backend, talking to an in-memory server."""
    return RedisCache(
        "redis://unused", {"OPTIONS": {"connection_class": fakeredis.FakeRedisConnection, "server": server}}
    )


@pytest.fixture
def redis_server(monkeypatch):
    server = fakeredis.FakeServer()
    monkeypatch.setattr(cache_module, "cache", redis_backend(server))
    monkeypatch.setattr(throttling.SimpleRateThrottle, "cache", redis_backend(server))
    return server


def test_routes_are_shared_between_processes(redis_server):
    first, second = FakeProvider("x"), FakeProvider("x")
    trip = request()
    planned = RouteFinder([first]).find(trip).routes[0].path
    reused = RouteFinder([second]).find(trip).routes[0].path  # as in another worker
    assert (first.calls, second.calls) == (1, 0)
    assert reused.points == planned.points and reused.at(100) == planned.at(100)


def test_the_heatmap_reuses_the_plan_through_redis(redis_server, online):  # noqa: F811
    departure = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    assert post(departure=departure).status_code == 200
    calls = len(online)
    assert post(departure=departure).status_code == 200
    assert len(online) == calls  # every route and forecast came from Redis
    assert post("heatmap", departure=departure).status_code == 200
    assert not any("openstreetmap" in url for url, _ in online[calls:])  # the routes were reused


def test_a_redis_outage_only_turns_the_cache_and_limits_off(redis_server, online):  # noqa: F811
    redis_server.connected = False
    with pytest.raises(redis.ConnectionError):
        redis_backend(redis_server).get("x")
    assert post().status_code == 200


def test_cache_versions_do_not_mix():
    SharedCache("x", 60, version=1).set("key", "old")
    assert SharedCache("x", 60, version=1).get("key") == "old"
    assert SharedCache("x", 60, version=2).get("key") is None
