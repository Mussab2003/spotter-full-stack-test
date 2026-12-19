"""Turns results into the JSON the API returns. `serializers.py` documents the same shape."""

from datetime import datetime

from core.geometry import simplify
from core.planner import Checkpoint, RouteReport
from core.ranking import explain, whole_miles
from core.risk import Risk, risk_label
from providers.geocoding import Place, timezone_at
from providers.routing import ROUTE_COUNT

from .heatmap import Heatmap, HeatmapPoint
from .services import HEATMAP_HOURS, RankedRoute, TripPlan

LEGAL_GROSS_LB = 80_000
BACKUP_WEATHER = (
    "The main weather service was unavailable, so some forecasts come from a backup. "
    "They are less detailed, and can understate short bursts of rain or snow."
)
FORECAST_FAILED = "Some weather forecasts could not be loaded. Affected checkpoints are marked Unknown."


def present_plan(plan: TripPlan) -> dict:
    trip, best = plan.trip, plan.ranked[0]
    return {
        "origin": _place(trip.origin),
        "destination": _place(trip.destination),
        "departure": _local(trip.departure, trip.origin.lat, trip.origin.lon),
        "load_lb": trip.load_lb,
        "checkpoint_miles": trip.checkpoint_miles,
        "routing_engine": trip.found.engine,
        "recommendation": {
            "route_id": None if best.report.average_risk is None else best.letter,
            "can_travel": _can_travel(best.report),
            "reason": explain([entry.report for entry in plan.ranked]),
        },
        "routes": [_route(entry, place) for place, entry in enumerate(plan.ranked, start=1)],
        "heatmap_points": [[round(lat, 3), round(lon, 3)] for lat, lon in plan.corridor],
        "warnings": _warnings(plan),
    }


def present_heatmap(heatmap: Heatmap) -> dict:
    first = heatmap.points[0]  # the origin
    return {
        "start": _local(heatmap.departure, first.lat, first.lon),
        "hours": list(range(HEATMAP_HOURS + 1)),
        "points": [_heatmap_point(point) for point in heatmap.points],
        "warnings": _weather_warnings(heatmap),
    }


def _heatmap_point(point: HeatmapPoint) -> dict:
    return {
        "lat": round(point.lat, 4),
        "lon": round(point.lon, 4),
        "wind_mph": [w.wind_mph for w in point.weather],
        "rain_in_hr": [w.rain_in_hr for w in point.weather],
        "snow_in_hr": [w.snow_in_hr for w in point.weather],
        "risk_level": point.risk,
    }


def _can_travel(report: RouteReport) -> bool | None:
    """False if any part is No Travel; None if missing weather leaves it undecided.

    True does not mean safe: the route can still have Severe miles.
    """
    if report.miles_at(Risk.NO_TRAVEL) > 0:
        return False
    return None if report.unknown_miles > 0 else True


def _warnings(plan: TripPlan) -> list[str]:
    warnings = []
    if plan.trip.load_lb > LEGAL_GROSS_LB:
        warnings.append("Loads above 80,000 lb exceed the usual US gross limit. Check this weight.")
    if len(plan.ranked) < ROUTE_COUNT:
        found = "1 distinct route was" if len(plan.ranked) == 1 else f"{len(plan.ranked)} distinct routes were"
        warnings.append(f"Only {found} found between these places.")
    if not plan.trip.found.for_trucks:
        warnings.append("Truck routing was unavailable for this trip, so routes and times are for a car.")
    warnings += _weather_warnings(plan)
    if not plan.forecast_failed and any(entry.report.unknown_miles > 0 for entry in plan.ranked):
        warnings.append(
            "Part of this trip is beyond the backup forecast and is marked Unknown."
            if plan.used_backup_weather
            else "Part of this trip is beyond the 16-day forecast and is marked Unknown."
        )
    return warnings


def _weather_warnings(result: TripPlan | Heatmap) -> list[str]:
    warnings = []
    if result.used_backup_weather:
        warnings.append(BACKUP_WEATHER)
    if result.forecast_failed:
        warnings.append(FORECAST_FAILED)
    return warnings


def _route(entry: RankedRoute, place: int) -> dict:
    report, path = entry.report, entry.route.path
    end = path.at(path.total_miles)
    average = report.average_risk
    return {
        "id": entry.letter,
        "rank": place,
        "roads": list(entry.route.roads),
        "distance_miles": round(path.total_miles, 1),
        "duration_minutes": round(path.total_hours * 60),
        "arrival": _local(report.checkpoints[-1].eta, end.lat, end.lon),
        "can_travel": _can_travel(report),
        "average_risk": None if average is None else round(average, 2),
        "worst_risk": risk_label(report.worst_risk),
        "miles_by_risk": {
            **{level.name.lower(): whole_miles(report.miles_at(level)) for level in Risk},
            "unknown": whole_miles(report.unknown_miles),
        },
        "checkpoints": [_checkpoint(c) for c in report.checkpoints],
        "geometry": [[round(lat, 5), round(lon, 5)] for lat, lon in simplify(path.points)],
    }


def _checkpoint(c: Checkpoint) -> dict:
    return {
        "mile": round(c.position.mile, 1),
        "lat": round(c.position.lat, 5),
        "lon": round(c.position.lon, 5),
        "eta": _local(c.eta, c.position.lat, c.position.lon),
        "wind_mph": c.weather.wind_mph,
        "gust_mph": c.weather.gust_mph,
        "rain_in_hr": c.weather.rain_in_hr,
        "snow_in_hr": c.weather.snow_in_hr,
        "risk": risk_label(c.risk),
        "risk_level": c.risk,
    }


def _place(place: Place) -> dict:
    return {"name": place.name, "lat": place.lat, "lon": place.lon}


def _local(when: datetime, lat: float, lon: float) -> dict:
    """A moment as the clock reads at that spot, with its zone name."""
    zone = timezone_at(lat, lon)
    return {"time": when.astimezone(zone).isoformat(timespec="minutes"), "zone": zone.key}
