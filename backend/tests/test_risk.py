import pytest

from core.risk import Risk, classify, rain_risk, snow_risk, wind_risk

L, M, H, S, N = Risk


@pytest.mark.parametrize(
    "mph, expected",
    [
        (0, L),
        (24.9, L),
        (25, M),
        (34, M),
        (34.5, M),
        (34.9, M),
        (35, H),
        (44.9, H),
        (45, S),
        (54.9, S),
        (55, N),
        (90, N),
    ],
)
def test_wind_bands_for_a_light_load(mph, expected):
    assert wind_risk(mph, 10_000) is expected


@pytest.mark.parametrize(
    "mph, load, expected",
    [
        (45, 30_000, S),  # "over 30,000" excludes exactly 30,000
        (45, 30_001, N),
        (44.9, 30_001, H),
        (35, 40_000, H),  # "over 40,000" excludes exactly 40,000
        (35, 40_001, S),
        (44.9, 40_001, S),
        (34.9, 80_000, M),
        (55, 1, N),
    ],
)
def test_load_rules(mph, load, expected):
    assert wind_risk(mph, load) is expected


@pytest.mark.parametrize(
    "rate, expected",
    [(0, L), (0.099, L), (0.10, M), (0.249, M), (0.25, H), (0.499, H), (0.50, S), (1.00, S), (1.001, N)],
)
def test_rain_bands(rate, expected):
    assert rain_risk(rate) is expected


@pytest.mark.parametrize(
    "rate, expected",
    [(0, L), (0.499, L), (0.5, M), (0.999, M), (1.0, H), (1.999, H), (2.0, S), (3.0, S), (3.001, N)],
)
def test_snow_bands(rate, expected):
    assert snow_risk(rate) is expected


def test_the_worst_condition_wins():
    assert classify(10, 0.6, 0.7, 20_000) is S
    assert classify(36, 0.0, 2.5, 20_000) is S
    assert classify(0, 0, 3.5, 20_000) is N
    assert classify(36, 1.5, 0, 45_000) is N  # a load rule never lowers the level


def test_missing_weather_is_unknown_not_low():
    assert classify(None, 0, 0, 20_000) is None
    assert classify(50, None, 0, 20_000) is None
    assert classify(60, None, None, 20_000) is N  # already certain
