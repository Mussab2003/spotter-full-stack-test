import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from core.geometry import RoutePath, haversine_miles, overlap
from providers import http
from providers.http import NoRouteError, ProviderError, ProviderUnavailableError
from providers.pauses import PAUSE_SECONDS
from providers.routing import alternatives, valhalla
from providers.routing.base import Route, RouteRequest, RoutingProvider
from providers.routing.finder import RouteFinder
from providers.routing.osrm import OsrmProvider
from providers.routing.tomtom import TomTomProvider
from providers.routing.valhalla import ValhallaProvider

FIXTURES = Path(__file__).parent / "fixtures"
CHICAGO, NEW_YORK = (41.88, -87.63), (40.71, -74.0)
DALLAS, FORT_WORTH = (32.777, -96.797), (32.755, -97.33)
LOS_ANGELES = (34.05, -118.24)


def request(origin=CHICAGO, destination=NEW_YORK, load_lb=38_000, departure=None):
    return RouteRequest(origin, destination, departure or datetime.now(UTC) + timedelta(days=1), load_lb)


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def reply(monkeypatch, handler):
    """Answer every routing HTTP request with `handler`, and record the calls."""
    calls = []

    def fake(method, url, **kwargs):
        calls.append((url, kwargs))
        return handler(url, kwargs)

    monkeypatch.setattr(http, "request_json", fake)
    return calls


def valhalla_replies(url, kwargs):
    if "/locate" in url:
        return 200, []
    assert "valhalla" in url, "only Valhalla should be called"
    return 200, load("valhalla_chicago_new_york.json")


# --- Choosing a provider


def a_route(lat=40.0, hours=10.0):
    return Route(RoutePath([(lat, -90), (lat, -80)], [0, 530], [0, hours]), ("I 80",))


class FakeProvider(RoutingProvider):
    for_trucks = True

    def __init__(self, name, error=None, handles=True):
        self.name, self.error, self.handles, self.calls = name, error, handles, 0

    def can_handle(self, request):
        return self.handles

    def fetch(self, request, via=None):
        self.calls += 1
        if self.error:
            raise self.error
        return [a_route(40), a_route(41), a_route(42)]


def test_a_provider_must_implement_fetch():
    class Incomplete(RoutingProvider):
        name = "incomplete"

    with pytest.raises(TypeError):
        Incomplete()


def test_the_first_working_provider_is_used():
    first, second = FakeProvider("first"), FakeProvider("second")
    assert RouteFinder([first, second]).find(request()).engine == "first"
    assert second.calls == 0


@pytest.mark.parametrize("error", [ProviderError("bad reply"), ProviderUnavailableError("HTTP 403")])
def test_any_failure_moves_to_the_next_provider(error):
    finder = RouteFinder([FakeProvider("first", error), FakeProvider("second", error), FakeProvider("third")])
    assert finder.find(request()).engine == "third"


def test_an_unsuitable_provider_is_never_called():
    skipped = FakeProvider("skipped", handles=False)
    assert RouteFinder([skipped, FakeProvider("next")]).find(request()).engine == "next"
    assert skipped.calls == 0


def test_no_route_is_a_final_answer():
    second = FakeProvider("second")
    with pytest.raises(NoRouteError):
        RouteFinder([FakeProvider("first", NoRouteError()), second]).find(request())
    assert second.calls == 0


def test_an_unavailable_provider_rests_and_then_returns(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("time.monotonic", lambda: now[0])
    first, second = FakeProvider("first", ProviderUnavailableError("HTTP 429")), FakeProvider("second")
    finder = RouteFinder([first, second])
    for load_lb in (1, 2, 3):  # three different trips
        assert finder.find(request(load_lb=load_lb)).engine == "second"
    assert first.calls == 1
    first.error = None
    now[0] += PAUSE_SECONDS
    assert finder.find(request(load_lb=4)).engine == "first"


def test_a_resting_provider_is_still_the_last_resort():
    first = FakeProvider("first", ProviderUnavailableError("down"))
    second = FakeProvider("second")
    finder = RouteFinder([first, second])
    finder.find(request(load_lb=1))
    first.error, second.error = None, ProviderUnavailableError("down")
    assert finder.find(request(load_lb=2)).engine == "first"


def test_all_providers_failing_is_an_error():
    with pytest.raises(ProviderError):
        RouteFinder([FakeProvider("only", ProviderError("bad"))]).find(request())


def test_the_same_trip_is_cached():
    provider = FakeProvider("only")
    finder, trip = RouteFinder([provider]), request()
    finder.find(trip)
    calls = provider.calls
    assert finder.find(trip).engine == "only"
    assert provider.calls == calls
    assert provider.calls == 1


def test_routes_that_may_not_be_stored_are_fetched_again():
    provider = FakeProvider("strict")
    provider.may_be_cached = False
    finder, trip = RouteFinder([provider]), request()
    finder.find(trip)
    finder.find(trip)
    assert provider.calls == 2
    assert not TomTomProvider.may_be_cached


# --- TomTom. The reply below follows TomTom's documentation; it is not a recording.


def tomtom_reply():
    return {
        "routes": [
            {
                "summary": {"lengthInMeters": 160_934, "travelTimeInSeconds": 7200},
                "legs": [
                    {"points": [{"latitude": 40, "longitude": -100}, {"latitude": 40, "longitude": -99.5}]},
                    {"points": [{"latitude": 40, "longitude": -99.5}, {"latitude": 40, "longitude": -98}]},
                ],
                "progress": [
                    {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
                    {"pointIndex": 1, "distanceInMeters": 40_000, "travelTimeInSeconds": 3600},
                    {"pointIndex": 3, "distanceInMeters": 160_934, "travelTimeInSeconds": 7200},
                ],
                "guidance": {
                    "instructions": [
                        {"routeOffsetInMeters": 0, "street": "Main Street"},
                        {"routeOffsetInMeters": 900, "roadNumbers": ["I-80 W", "US-6"]},
                        {"routeOffsetInMeters": 160_934},
                    ]
                },
            }
        ]
    }


def test_tomtom_is_skipped_without_a_key():
    assert not TomTomProvider("").can_handle(request())
    assert TomTomProvider("key").can_handle(request(LOS_ANGELES))


def test_tomtom_reads_distance_time_and_roads(monkeypatch):
    reply(monkeypatch, lambda url, kw: (200, tomtom_reply()))
    [route] = TomTomProvider("key").fetch(request())
    assert route.path.total_miles == pytest.approx(100, abs=0.01)
    assert route.path.total_hours == 2
    assert route.path.at(40_000 / 1609.344).hours == pytest.approx(1)  # the slow first part
    assert route.roads == ("I-80", "Main Street")


def test_tomtom_is_told_about_the_truck_and_departure(monkeypatch):
    calls = reply(monkeypatch, lambda url, kw: (200, tomtom_reply()))
    trip = request(load_lb=20_000, departure=datetime(2099, 1, 2, 6, tzinfo=UTC))
    provider = TomTomProvider("key")
    provider.fetch(trip)
    provider.fetch(trip, via=(41, -80))
    (url, direct), (via_url, via) = calls
    assert "41.880000,-87.630000:40.710000,-74.000000" in url and via_url.count(":") == url.count(":") + 1
    assert direct["params"]["travelMode"] == "truck"
    assert direct["params"]["vehicleWeight"] == 24_948  # 55,000 lb with the truck itself
    assert direct["params"]["departAt"] == "2099-01-02T06:00:00+00:00"
    # Looking for alternatives is what makes TomTom slow, so it must never be asked to.
    assert "maxAlternatives" not in direct["params"] | via["params"]


def test_tomtom_never_gets_a_departure_in_the_past(monkeypatch):
    calls = reply(monkeypatch, lambda url, kw: (200, tomtom_reply()))
    TomTomProvider("key").fetch(request(departure=datetime.now(UTC) - timedelta(minutes=30)))
    assert datetime.fromisoformat(calls[0][1]["params"]["departAt"]) > datetime.now(UTC)


@pytest.mark.parametrize(
    "code, expected",
    [("NO_ROUTE_FOUND", NoRouteError), ("MAP_MATCHING_FAILURE", NoRouteError), ("BAD_INPUT", ProviderError)],
)
def test_tomtom_errors(monkeypatch, code, expected):
    reply(monkeypatch, lambda url, kw: (400, {"detailedError": {"code": code, "message": "x"}}))
    with pytest.raises(expected):
        TomTomProvider("key").fetch(request())


@pytest.mark.parametrize("body", [{}, {"routes": [{}]}, {"routes": [{**tomtom_reply()["routes"][0], "progress": []}]}])
def test_an_unexpected_tomtom_reply_is_a_provider_error(monkeypatch, body):
    reply(monkeypatch, lambda url, kw: (200, body))
    with pytest.raises(ProviderError):
        TomTomProvider("key").fetch(request())


def test_gross_weight_includes_the_truck_up_to_the_legal_limit():
    assert request(load_lb=10_000).gross_lb == 45_000
    assert request(load_lb=60_000).gross_lb == 80_000


def test_tomtom_requests_are_spread_over_time(monkeypatch):
    now, starts = [100.0], []
    monkeypatch.setattr("time.monotonic", lambda: now[0])
    monkeypatch.setattr("time.sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
    reply(monkeypatch, lambda url, kw: (starts.append(now[0]), (200, tomtom_reply()))[1])
    provider = TomTomProvider("key")
    for _ in range(11):
        provider.fetch(request())
    assert starts[:5] == [100.0] * 5  # one search is never held up
    assert all(later - earlier > 1 for earlier, later in zip(starts, starts[5:]))


# --- Valhalla and OSRM


def test_valhalla_totals_and_ends_match_the_response(monkeypatch):
    reply(monkeypatch, valhalla_replies)
    route = ValhallaProvider().fetch(request())[0]
    summary = load("valhalla_chicago_new_york.json")["trip"]["summary"]
    assert route.path.total_miles == pytest.approx(summary["length"])
    assert route.path.total_hours == pytest.approx(summary["time"] / 3600)
    assert haversine_miles(route.path.points[0], CHICAGO) < 1
    assert haversine_miles(route.path.points[-1], NEW_YORK) < 1
    assert route.roads


def test_valhalla_skips_trips_over_its_limit():
    assert ValhallaProvider().can_handle(request())
    assert not ValhallaProvider().can_handle(request(LOS_ANGELES))


@pytest.mark.parametrize("code, expected", [(442, NoRouteError), (154, ProviderError)])
def test_valhalla_errors(monkeypatch, code, expected):
    reply(monkeypatch, lambda url, kw: (400, {"error_code": code}))
    with pytest.raises(expected):
        ValhallaProvider().fetch(request())


def test_osrm_totals_match_the_response(monkeypatch):
    data = load("osrm_dallas_fort_worth.json")
    reply(monkeypatch, lambda url, kw: (200, data))
    route = OsrmProvider().fetch(request(DALLAS, FORT_WORTH))[0]
    assert route.path.total_miles == pytest.approx(data["routes"][0]["distance"] / 1609.344)


def test_osrm_rejects_a_start_far_from_any_road(monkeypatch):
    data = load("osrm_dallas_fort_worth.json")
    data["waypoints"][0]["distance"] = 900_000
    reply(monkeypatch, lambda url, kw: (200, data))
    with pytest.raises(NoRouteError):
        OsrmProvider().fetch(request(DALLAS, FORT_WORTH))


# --- Filling up to three routes


def test_a_missing_route_is_built_through_a_highway(monkeypatch):
    data = load("valhalla_chicago_new_york.json")

    def handler(url, kwargs):
        if "/locate" in url:
            return 200, [{"edges": [{"correlated_lat": 40.2, "correlated_lon": -80.9}]}, {"edges": None}]
        if len(kwargs["json"]["locations"]) == 3:
            return 200, data["alternates"][0]
        return 200, {"trip": data["trip"]}

    reply(monkeypatch, handler)
    routes = alternatives.three_routes(ValhallaProvider(), request())
    assert len(routes) == 2
    assert overlap(routes[0].path, routes[1].path) <= alternatives.MAX_OVERLAP


def test_the_search_widens_only_when_routes_are_still_missing(monkeypatch):
    searched = []

    def highways(points, road_class):
        searched.append(road_class)
        return [(0, 0)]

    class Sparse(FakeProvider):
        def fetch(self, request, via=None):
            if via is None:
                return [a_route(40), a_route(41)]
            return [a_route(40 if searched[-1] == "trunk" else 42)]

    monkeypatch.setattr(alternatives, "nearest_highways", highways)
    assert len(alternatives.three_routes(Sparse("sparse"), request())) == 3
    assert searched == ["trunk", "primary"]
    searched.clear()
    assert len(alternatives.three_routes(FakeProvider("full"), request())) == 3
    assert searched == []


def test_a_slow_provider_is_asked_for_everything_at_once(monkeypatch):
    together = threading.Barrier(3, timeout=5)  # opens only if all three requests overlap

    class Slow(FakeProvider):
        search_at_once = True

        def fetch(self, request, via=None):
            together.wait()
            return [a_route(40 if via is None else via[0])]

    monkeypatch.setattr(alternatives, "nearest_highways", lambda points, road_class: [(41, 0), (42, 0)])
    assert len(alternatives.three_routes(Slow("slow"), request())) == 3


def test_a_failed_direct_route_still_moves_to_the_next_provider(monkeypatch):
    monkeypatch.setattr(alternatives, "nearest_highways", lambda points, road_class: [(41, 0)])
    first = FakeProvider("first", ProviderUnavailableError("down"))
    first.search_at_once = True
    assert RouteFinder([first, FakeProvider("second")]).find(request()).engine == "second"


def test_duplicate_and_very_slow_routes_are_dropped():
    kept = alternatives.select_distinct([a_route(40), a_route(40, 11), a_route(41, 30), a_route(42, 12)])
    assert [r.path.total_hours for r in kept] == [10, 12]


def test_a_failed_highway_lookup_is_harmless(monkeypatch):
    def down(url, kwargs):
        raise ProviderError("down")

    reply(monkeypatch, down)
    assert valhalla.nearest_highways([CHICAGO], "trunk") == []
