import pytest

from core.geometry import (
    RoutePath,
    Section,
    backtrack_miles,
    decode_polyline,
    haversine_miles,
    overlap,
    owned_miles,
    simplify,
)


def line(miles, hours=None, lat=40.0, points=11):
    """A straight eastward route."""
    steps = points - 1
    hours = miles / 50 if hours is None else hours
    return RoutePath(
        [(lat, -100 + i * miles / steps / 52.9) for i in range(points)],
        [miles * i / steps for i in range(points)],
        [hours * i / steps for i in range(points)],
    )


def test_decodes_googles_documented_example():
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5) == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_haversine_dallas_to_denver():
    assert haversine_miles((32.777, -96.797), (39.739, -104.990)) == pytest.approx(663, abs=3)


@pytest.mark.parametrize(
    "miles, spacing, expected",
    [
        (120, 50, [0, 50, 100, 120]),
        (100, 50, [0, 50, 100]),  # no duplicate destination
        (100.4, 50, [0, 50, 100.4]),  # nor a second one under a mile away
        (7, 10, [0, 7]),  # shorter than the spacing
    ],
)
def test_checkpoint_marks(miles, spacing, expected):
    marks = line(miles).checkpoint_miles(spacing)
    assert marks == pytest.approx(expected)
    assert sum(owned_miles(marks)) == pytest.approx(miles)


def test_each_checkpoint_owns_half_of_each_gap():
    assert owned_miles([0, 50, 100, 120]) == [25, 50, 35, 10]


def test_arrival_time_follows_section_speeds_not_the_average():
    points = [(40, -100), (40, -99), (40, -98)]
    path = RoutePath.from_sections(points, [Section(0, 1, 50, 2), Section(1, 2, 50, 1)], 100, 3)
    assert path.at(50).hours == pytest.approx(2)  # the average speed would say 1.5
    assert path.at(75).hours == pytest.approx(2.5)
    assert (path.total_miles, path.total_hours) == (100, 3)


def test_position_is_clamped_to_the_route():
    path = line(100)
    assert path.at(-5).mile == 0
    assert path.at(500).hours == path.total_hours


def test_overlap_separates_same_and_different_roads():
    assert overlap(line(400), line(400, points=37)) == 1
    assert overlap(line(400), line(400, lat=40.5)) == 0
    # A short route inside a longer one counts as shared, whichever comes first.
    assert overlap(line(200), line(400)) == overlap(line(400), line(200)) == 1


def test_backtracking_is_measured():
    assert backtrack_miles(line(100)) == 0
    out = [(40.0, -100 + i * 0.1) for i in range(11)]
    points = out + out[-2::-1]
    path = RoutePath(points, [i * 5.3 for i in range(21)], [i * 0.1 for i in range(21)])
    assert backtrack_miles(path) == pytest.approx(53, abs=4)


def test_simplify_keeps_corners_and_drops_straight_points():
    points = [(40, -100), (40, -99.5), (40, -99), (40.5, -99), (41, -99)]
    assert simplify(points) == [(40, -100), (40, -99), (41, -99)]
