"""Orders routes by the brief's preferences and explains the winner.

No Travel miles come first: the brief's list starts at Severe, but a route that
must not be driven can never beat one that can.
"""

from .planner import RouteReport
from .risk import Risk


def whole_miles(miles: float) -> int:
    """Round to a whole mile, but never hide a short hazard by showing it as 0."""
    return max(1, round(miles)) if miles > 0 else 0


def ranking_key(report: RouteReport) -> tuple:
    """Sort key, best first. Rounded so differences nobody can see don't decide."""
    average = report.average_risk
    return (
        report.unknown_miles > 0,
        whole_miles(report.miles_at(Risk.NO_TRAVEL)),
        whole_miles(report.miles_at(Risk.SEVERE)),
        whole_miles(report.miles_at(Risk.HIGH)),
        float("inf") if average is None else round(average, 2),
        round(report.path.total_hours * 60),
    )


def rank(reports: list[RouteReport]) -> list[RouteReport]:
    return sorted(reports, key=ranking_key)


def explain(ranked: list[RouteReport]) -> str:
    best = ranked[0]
    if best.average_risk is None:
        return "No forecast is available for these routes, so none can be recommended."

    parts = []
    blocked = whole_miles(best.miles_at(Risk.NO_TRAVEL))
    if blocked:
        parts.append(f"Do not travel: the best option still has {blocked} no-travel miles.")
    if best.unknown_miles > 0:
        parts.append(
            f"The forecast is missing for {whole_miles(best.unknown_miles)} miles of this route, "
            "so treat this pick as provisional."
        )
    elif len(ranked) == 1:
        parts.append("This is the only route found.")
    else:
        parts.append(_deciding_factor([ranking_key(report) for report in ranked]))
    if len(ranked) > 1:
        extra = round((best.path.total_hours - min(r.path.total_hours for r in ranked)) * 60)
        if extra > 0:
            parts.append(f"It takes {extra // 60}h {extra % 60:02d}m longer than the fastest route.")
        else:
            parts.append("It is also the fastest route.")
    return " ".join(parts)


def _deciding_factor(keys: list[tuple]) -> str:
    best, runner_up = keys[:2]
    same_weather = sum(key[:-1] == best[:-1] for key in keys)  # all but the travel time
    if same_weather == len(keys):
        tie = "All routes have the same weather risk, so the travel time decides."
    else:
        tie = (
            f"{same_weather} of the {len(keys)} routes tie for the lowest weather risk, and this is the faster of them."
        )
    reasons = (
        lambda a, b: "It is the safest route with a complete forecast.",
        lambda a, b: f"It has the fewest no-travel miles ({a} vs {b} on the next best).",
        lambda a, b: f"It has the fewest severe miles ({a} vs {b} on the next best).",
        lambda a, b: f"It has the fewest high-risk miles ({a} vs {b} on the next best).",
        lambda a, b: f"It has the lowest average risk ({a:.2f} vs {b:.2f} on the next best).",
        lambda a, b: tie,
    )
    for reason, a, b in zip(reasons, best, runner_up):
        if a != b:
            return reason(a, b)
    return "It ties with the next best route on both risk and time."
