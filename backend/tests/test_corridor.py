import pytest

from core.geometry import RoutePath, Section
from trips.corridor import MAX_POINTS, corridor_points


def path(lat, miles):
    return RoutePath.from_sections([(lat, -120.0), (lat, -75.0)], [Section(0, 1, miles, miles / 60)], miles, miles / 60)


@pytest.mark.parametrize("miles", [20, 300, 500, 560, 1100, 1120, 2800])
@pytest.mark.parametrize("spacing", [10, 25, 50])
def test_three_long_routes_stay_within_the_request_limit(miles, spacing):
    points = corridor_points([path(lat, miles) for lat in (30, 37, 44)], spacing)
    assert 0 < len(points) <= MAX_POINTS
    assert points[0] == (30, -120.0)  # the origin, which sets the time zone
