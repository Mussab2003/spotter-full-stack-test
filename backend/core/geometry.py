"""Route geometry: distances, and where the truck is at a given mile."""

import math
from bisect import bisect_left
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

EARTH_DIAMETER_MILES = 7917.6
MILES_PER_DEGREE = 69.0
MIN_CHECKPOINT_GAP_MILES = 1.0

Point = tuple[float, float]  # (latitude, longitude)


@dataclass(frozen=True)
class Section:
    """A stretch between two point indexes with the router's own miles and hours."""

    start: int
    end: int
    miles: float
    hours: float


@dataclass(frozen=True)
class Position:
    mile: float
    hours: float
    lat: float
    lon: float


def haversine_miles(a: Point, b: Point) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    half_dlat = (lat2 - lat1) / 2
    half_dlon = math.radians(b[1] - a[1]) / 2
    h = math.sin(half_dlat) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(half_dlon) ** 2
    return EARTH_DIAMETER_MILES * math.asin(min(1.0, math.sqrt(h)))


def decode_polyline(encoded: str, precision: int) -> list[Point]:
    """Decode a Google-style encoded polyline."""
    scale = 10**precision
    points, values, shift, result = [], [0, 0], 0, 0
    axis = 0
    for char in encoded:
        byte = ord(char) - 63
        result |= (byte & 0x1F) << shift
        shift += 5
        if byte < 0x20:
            values[axis] += ~(result >> 1) if result & 1 else result >> 1
            shift = result = 0
            if axis == 1:
                points.append((values[0] / scale, values[1] / scale))
            axis ^= 1
    return points


class RoutePath:
    """A route line that knows the cumulative miles and hours at every point."""

    def __init__(self, points: Sequence[Point], miles: Sequence[float], hours: Sequence[float]):
        if len(points) < 2 or not len(points) == len(miles) == len(hours):
            raise ValueError("A route needs at least two points, each with miles and hours.")
        self.points = list(points)
        self._miles = list(miles)
        self._hours = list(hours)

    @classmethod
    def from_sections(
        cls, points: Sequence[Point], sections: Iterable[Section], total_miles: float, total_hours: float
    ) -> "RoutePath":
        """Spread each section's miles and hours over its points by length.

        This keeps the router's slow city and fast highway sections, then scales
        the rounding error away so the totals match the router's exactly.
        """
        step_miles = [0.0] * len(points)
        step_hours = [0.0] * len(points)
        for section in sections:
            indexes = range(section.start + 1, section.end + 1)
            lengths = [haversine_miles(points[i - 1], points[i]) for i in indexes]
            total = sum(lengths)
            if not total:
                continue
            for i, length in zip(indexes, lengths):
                step_miles[i] = section.miles * length / total
                step_hours[i] = section.hours * length / total
        return cls(points, _cumulative(step_miles, total_miles), _cumulative(step_hours, total_hours))

    @property
    def total_miles(self) -> float:
        return self._miles[-1]

    @property
    def total_hours(self) -> float:
        return self._hours[-1]

    def at(self, mile: float) -> Position:
        mile = min(max(mile, 0.0), self.total_miles)
        i = max(1, bisect_left(self._miles, mile))
        start, end = self._miles[i - 1], self._miles[i]
        t = (mile - start) / (end - start) if end > start else 0.0
        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        hours = self._hours[i - 1] + (self._hours[i] - self._hours[i - 1]) * t
        return Position(mile, hours, lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)

    def checkpoint_miles(self, spacing: float) -> list[float]:
        """The start, every `spacing` miles, and the destination."""
        marks = [0.0]
        mark = spacing
        while mark <= self.total_miles - MIN_CHECKPOINT_GAP_MILES:
            marks.append(float(mark))
            mark += spacing
        marks.append(self.total_miles)
        return marks


def _cumulative(steps: Sequence[float], target: float) -> list[float]:
    total = sum(steps)
    if total <= 0:
        raise ValueError("A route must have a positive length and duration.")
    out, running = [], 0.0
    for step in steps:
        running += step
        out.append(running * target / total)
    out[-1] = target
    return out


def owned_miles(marks: Sequence[float]) -> list[float]:
    """Give each checkpoint half the gap to each neighbour; sums to the route length."""
    owned = [0.0] * len(marks)
    for i, (a, b) in enumerate(pairwise(marks)):
        half = (b - a) / 2
        owned[i] += half
        owned[i + 1] += half
    return owned


def offset_point(origin: Point, destination: Point, offset: float) -> Point:
    """A point beside the trip's midpoint, `offset` trip-lengths to one side."""
    lat = (origin[0] + destination[0]) / 2
    lon = (origin[1] + destination[1]) / 2
    shrink = math.cos(math.radians(lat))
    north = destination[0] - origin[0]
    east = (destination[1] - origin[1]) * shrink
    return lat + offset * east, lon - offset * north / shrink


def _near(a: Point, b: Point, miles: float) -> bool:
    # A cheap bounding check first: this runs many times per route pair.
    return abs(a[0] - b[0]) * MILES_PER_DEGREE <= miles and haversine_miles(a, b) <= miles


class _NearbyIndex:
    """Finds sampled route points near a location without comparing every pair."""

    def __init__(self, samples: Sequence[Position], radius: float):
        self.radius = radius
        self._lat_cell = radius / MILES_PER_DEGREE
        widest = max(abs(s.lat) for s in samples)
        self._lon_cell = self._lat_cell / max(0.05, math.cos(math.radians(min(widest + 1, 89))))
        self._cells: dict[tuple[int, int], list[Position]] = {}
        for sample in samples:
            self._cells.setdefault(self._key(sample), []).append(sample)

    def _key(self, p: Position) -> tuple[int, int]:
        return math.floor(p.lat / self._lat_cell), math.floor(p.lon / self._lon_cell)

    def near(self, p: Position) -> Iterable[Position]:
        row, col = self._key(p)
        for r in (row - 1, row, row + 1):
            for c in (col - 1, col, col + 1):
                for other in self._cells.get((r, c), ()):
                    if _near((p.lat, p.lon), (other.lat, other.lon), self.radius):
                        yield other


def _samples(path: RoutePath, count: int = 400) -> list[Position]:
    return [path.at(path.total_miles * i / count) for i in range(count + 1)]


def overlap(a: RoutePath, b: RoutePath) -> float:
    """How much two routes share a road (0 to 1), as a share of whichever shares more."""
    return max(_share_along(a, b), _share_along(b, a))


def _share_along(a: RoutePath, b: RoutePath) -> float:
    """The share of route `a` that runs along route `b`."""
    a_samples = _samples(a)
    # The radius must exceed half of b's sample gap, or a shared road looks different.
    index = _NearbyIndex(_samples(b), max(0.3, b.total_miles / 400))
    return sum(any(index.near(p)) for p in a_samples) / len(a_samples)


def backtrack_miles(path: RoutePath, spacing: float = 0.5) -> float:
    """Miles driven over road the route has already used (an out-and-back spur)."""
    count = max(2, math.ceil(path.total_miles / spacing))
    samples = _samples(path, count)
    index = _NearbyIndex(samples, 0.3)
    repeated = sum(any(p.mile - q.mile > 2.0 for q in index.near(p)) for p in samples)
    return repeated * path.total_miles / count


def simplify(points: Sequence[Point], tolerance_miles: float = 0.03) -> list[Point]:
    """Douglas-Peucker simplification, so the browser draws far fewer points."""
    if len(points) < 3:
        return list(points)
    shrink = math.cos(math.radians(points[len(points) // 2][0]))
    lat, lon = np.array(points, dtype=float).T
    x, y = lon * shrink * MILES_PER_DEGREE, lat * MILES_PER_DEGREE
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        # Whole arrays at once: a long route has over 15,000 points.
        px, py = x[first + 1 : last] - x[first], y[first + 1 : last] - y[first]
        dx, dy = x[last] - x[first], y[last] - y[first]
        squared = dx * dx + dy * dy
        t = np.clip((px * dx + py * dy) / squared, 0, 1) if squared else 0.0
        distances = (px - t * dx) ** 2 + (py - t * dy) ** 2
        worst = int(distances.argmax())
        if distances[worst] > tolerance_miles**2:
            index = first + 1 + worst
            keep.add(index)
            stack += [(first, index), (index, last)]
    return [points[i] for i in sorted(keep)]
