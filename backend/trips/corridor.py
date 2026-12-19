"""Chooses the points where the heatmap shows the weather."""

from core.geometry import MILES_PER_DEGREE, Point, RoutePath, haversine_miles, offset_point

MIN_GAP_MILES = 15
ROWS = 30
MAX_POINTS = 450  # three routes, three columns, and 50% more rows after rounding to the spacing


def corridor_points(paths: list[RoutePath], spacing: int) -> list[Point]:
    """Points on and beside every route, without near-duplicates.

    Where possible the on-route points are the plan's own checkpoints, whose
    forecasts are already cached. The weather API limits locations per minute.
    """
    longest = max(path.total_miles for path in paths)
    gap = max(MIN_GAP_MILES, longest / ROWS)
    if spacing <= gap:
        gap = round(gap / spacing) * spacing
    cells: dict[tuple[int, int], Point] = {}
    for path in paths:
        line = [(p.lat, p.lon) for p in map(path.at, path.checkpoint_miles(gap))]
        for i, point in enumerate(line):
            before, after = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
            for lat, lon in (point, *_beside(point, before, after, gap)):
                key = (round(lat * MILES_PER_DEGREE / gap), round(lon * MILES_PER_DEGREE / gap))
                cells.setdefault(key, (lat, lon))
    return list(cells.values())


def _beside(point: Point, before: Point, after: Point, miles: float) -> list[Point]:
    """The points `miles` to the left and right of the direction of travel."""
    length = haversine_miles(before, after)
    if length == 0:
        return []
    middle = offset_point(before, after, 0)
    sides = (offset_point(before, after, sign * miles / length) for sign in (1, -1))
    return [(point[0] + lat - middle[0], point[1] + lon - middle[1]) for lat, lon in sides]
