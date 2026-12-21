from datetime import UTC, datetime, timedelta

import pytest

from core.planner import score_route
from core.ranking import explain, rank
from core.risk import Risk
from core.weather import NO_WEATHER, Weather
from tests.test_geometry import line

DEPARTURE = datetime(2026, 12, 19, 12, tzinfo=UTC)
CALM = Weather(5, 8, 0, 0)
MODERATE, HIGH, SEVERE, BLOCKED = (Weather(mph, mph, 0, 0) for mph in (30, 40, 50, 60))


def report(*weather, hours=10.0, miles=None):
    """A route with one checkpoint every 10 miles, given the weather at each."""
    miles = miles or (len(weather) - 1) * 10
    readings = iter(weather)
    return score_route(line(miles, hours), DEPARTURE, 20_000, 10, lambda *_: next(readings))


def test_weather_is_requested_at_the_arrival_time():
    asked = []
    score_route(line(100, 4), DEPARTURE, 1, 50, lambda lat, lon, when: asked.append(when) or CALM)
    assert asked == [DEPARTURE + timedelta(hours=h) for h in (0, 2, 4)]


def test_miles_and_average_risk():
    result = report(CALM, HIGH, SEVERE, CALM)
    assert [result.miles_at(level) for level in Risk] == pytest.approx([10, 0, 10, 10, 0])
    assert result.average_risk == pytest.approx((2 * 10 + 3 * 10) / 30)
    assert result.worst_risk is Risk.SEVERE


def test_unknown_miles_do_not_lower_the_average():
    result = report(HIGH, HIGH, NO_WEATHER)
    assert result.unknown_miles == pytest.approx(5)
    assert result.average_risk == pytest.approx(2)


@pytest.mark.parametrize(
    "better, worse",
    [
        (report(SEVERE, SEVERE, SEVERE), report(CALM, CALM, BLOCKED)),  # no-travel miles come first
        (report(HIGH, HIGH, HIGH), report(CALM, CALM, SEVERE)),  # then severe
        (report(MODERATE, MODERATE, MODERATE), report(CALM, CALM, HIGH)),  # then high
        (report(CALM, CALM, MODERATE, hours=20), report(CALM, MODERATE, CALM, hours=1)),  # then average
        (report(CALM, CALM, CALM, hours=9), report(CALM, CALM, CALM, hours=10)),  # then time
        (report(BLOCKED, CALM, CALM), report(CALM, NO_WEATHER, CALM)),  # unknown is never preferred
    ],
)
def test_ranking_order(better, worse):
    assert rank([worse, better])[0] is better
    assert rank([better, worse])[0] is better


def test_invisible_differences_do_not_outrank_time():
    slower = report(HIGH, CALM, CALM, miles=20, hours=12)
    faster = report(HIGH, CALM, CALM, miles=20.01, hours=10)
    assert rank([slower, faster])[0] is faster


def test_explanations():
    calm, severe = report(CALM, CALM, hours=2), report(SEVERE, SEVERE, hours=1.5)
    assert explain(rank([severe, calm])) == (
        "It has the fewest severe miles (0 vs 10 on the next best). It takes 0h 30m longer than the fastest route."
    )
    assert explain([report(BLOCKED, BLOCKED)]).startswith("Do not travel")
    assert "none can be recommended" in explain([report(NO_WEATHER, NO_WEATHER)])
    partial = explain([report(CALM, NO_WEATHER, hours=2), report(NO_WEATHER, CALM, hours=3)])
    assert "provisional" in partial and "weather risk" not in partial
    twin = report(CALM, CALM, hours=2)
    assert "ties" in explain([calm, twin])


def test_a_tie_does_not_claim_that_every_route_is_equal():
    calm, slower = report(CALM, CALM, hours=2), report(CALM, CALM, hours=3)
    risky = report(HIGH, HIGH, hours=1.5)
    assert explain(rank([risky, slower, calm])) == (
        "2 of the 3 routes tie for the lowest weather risk, and this is the faster of them. "
        "It takes 0h 30m longer than the fastest route."
    )
    assert explain(rank([slower, calm])) == (
        "All routes have the same weather risk, so the travel time decides. It is also the fastest route."
    )
