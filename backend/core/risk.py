"""Weather risk rules from the assignment brief.

Two bands in the brief share a boundary (0.25 in/hr is in both Moderate and
High). A shared boundary takes the higher level, the safer reading. The top
band is different: the brief says "> 1.00" and "> 3.0", so exactly 1.00 in/hr
of rain or 3.0 in/hr of snow is still Severe.
"""

from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").capitalize()


UNKNOWN_LABEL = "Unknown"


def risk_label(level: Risk | None) -> str:
    return UNKNOWN_LABEL if level is None else level.label


def wind_risk(mph: float, load_lb: float) -> Risk:
    """Wind is the only condition whose level depends on the load."""
    if mph >= 55:
        return Risk.NO_TRAVEL
    if mph >= 45:
        return Risk.NO_TRAVEL if load_lb > 30_000 else Risk.SEVERE
    if mph >= 35:
        return Risk.SEVERE if load_lb > 40_000 else Risk.HIGH
    if mph >= 25:
        return Risk.MODERATE
    return Risk.LOW


def rain_risk(inches_per_hour: float) -> Risk:
    return _banded(inches_per_hour, 0.10, 0.25, 0.50, 1.00)


def snow_risk(inches_per_hour: float) -> Risk:
    return _banded(inches_per_hour, 0.5, 1.0, 2.0, 3.0)


def _banded(value, moderate, high, severe, severe_max) -> Risk:
    if value > severe_max:
        return Risk.NO_TRAVEL
    if value >= severe:
        return Risk.SEVERE
    if value >= high:
        return Risk.HIGH
    if value >= moderate:
        return Risk.MODERATE
    return Risk.LOW


def classify(
    wind_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
    load_lb: float,
) -> Risk | None:
    """The worst level across wind, rain and snow.

    Returns None (unknown) when a reading is missing, unless another reading
    already proves No Travel, which no missing value could change.
    """
    levels = [
        None if wind_mph is None else wind_risk(wind_mph, load_lb),
        None if rain_in_hr is None else rain_risk(rain_in_hr),
        None if snow_in_hr is None else snow_risk(snow_in_hr),
    ]
    if Risk.NO_TRAVEL in levels:
        return Risk.NO_TRAVEL
    if None in levels:
        return None
    return max(levels)
