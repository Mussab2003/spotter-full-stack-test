"""Input checks, and the documented shape of every response."""

from datetime import datetime

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.risk import UNKNOWN_LABEL, Risk

from .corridor import MAX_POINTS
from .heatmap import HeatmapRequest
from .services import TripRequest

SPACINGS = (10, 25, 50)
MAX_LOAD_LB = 1_000_000  # beyond this it is a typing mistake, not a load


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _messages(text: str) -> dict:
    return {"required": text, "null": text, "invalid": text}


# Each field accepts only its own JSON type: DRF's fields would turn `true` into 1.
# The range checks are also False for NaN, and reject infinity.


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string", "minLength": 2, "maxLength": 200},
            {
                "type": "object",
                "properties": {"lat": {"type": "number"}, "lon": {"type": "number"}},
                "required": ["lat", "lon"],
            },
        ]
    }
)
class PlaceField(serializers.Field):
    default_error_messages = _messages(
        'Enter a place name, or coordinates as {{"lat": ..., "lon": ...}}.'  # doubled: DRF formats it
    )

    def to_internal_value(self, data):
        if isinstance(data, str) and 2 <= len(data.strip()) <= 200:
            return data.strip()
        if isinstance(data, dict):
            lat, lon = data.get("lat"), data.get("lon")
            if _is_number(lat) and _is_number(lon) and abs(lat) <= 90 and abs(lon) <= 180:
                return float(lat), float(lon)
        self.fail("invalid")


@extend_schema_field({"type": "string", "format": "date-time"})
class DepartureField(serializers.Field):
    """Keeps a missing UTC offset missing, because it means local time at the origin."""

    default_error_messages = _messages("Enter a date and time such as 2026-12-19T06:00.")

    def to_internal_value(self, data):
        try:
            return datetime.fromisoformat(data)
        except (TypeError, ValueError):
            self.fail("invalid")


@extend_schema_field({"type": "number", "minimum": 0, "exclusiveMinimum": True, "maximum": MAX_LOAD_LB})
class LoadField(serializers.Field):
    default_error_messages = {
        **_messages("Enter a load weight above 0 lb."),
        "too_heavy": f"Enter a load weight of at most {MAX_LOAD_LB:,} lb.",
    }

    def to_internal_value(self, data):
        if not _is_number(data) or not data > 0:
            self.fail("invalid")
        if data > MAX_LOAD_LB:
            self.fail("too_heavy")
        return float(data)


@extend_schema_field({"type": "integer", "enum": list(SPACINGS)})
class SpacingField(serializers.Field):
    default_error_messages = _messages("Choose 10, 25 or 50 miles.")

    def to_internal_value(self, data):
        if not _is_number(data) or data not in SPACINGS:
            self.fail("invalid")
        return int(data)


class TripRequestSerializer(serializers.Serializer):
    origin = PlaceField(help_text="A place name, or exact coordinates.")
    destination = PlaceField(help_text="A place name, or exact coordinates.")
    departure = DepartureField(help_text="Local time at the origin, unless it has a UTC offset.")
    load_lb = LoadField(help_text="Cargo weight, without the truck.")
    checkpoint_miles = SpacingField(default=25, help_text="Distance between weather checkpoints.")

    def to_trip(self) -> TripRequest:
        return TripRequest(**self.validated_data)


@extend_schema_field(
    {
        "type": "array",
        "minItems": 1,
        "maxItems": MAX_POINTS,
        "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
    }
)
class PointsField(serializers.Field):
    default_error_messages = _messages(f"Send 1 to {MAX_POINTS} points, each as [lat, lon].")

    def to_internal_value(self, data):
        if isinstance(data, list) and 1 <= len(data) <= MAX_POINTS and all(map(self._is_point, data)):
            return [(float(lat), float(lon)) for lat, lon in data]
        self.fail("invalid")

    @staticmethod
    def _is_point(value) -> bool:
        return (
            isinstance(value, list)
            and len(value) == 2
            and all(map(_is_number, value))
            and abs(value[0]) <= 90
            and abs(value[1]) <= 180
        )


class HeatmapRequestSerializer(serializers.Serializer):
    points = PointsField(help_text="`heatmap_points` from the plan.")
    departure = DepartureField(help_text="`departure.time` from the plan. This is hour 0.")
    load_lb = LoadField(help_text="Cargo weight, without the truck.")

    def to_trip(self) -> HeatmapRequest:
        return HeatmapRequest(**self.validated_data)


class PlaceQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=200, help_text="What has been typed so far.")


# The serializers below only document responses. Pushing thousands of points through
# DRF fields is slow, so `presenters.py` builds the JSON and a test compares the two.

RISK_LABELS = [*(level.label for level in Risk), UNKNOWN_LABEL]
RISK_LEVEL_HELP = "0 Low, 1 Moderate, 2 High, 3 Severe, 4 No travel; null when the forecast is missing."


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField(help_text="Safe to show to the user.")
    field = serializers.CharField(allow_null=True)


class ErrorSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


class PlaceSerializer(serializers.Serializer):
    name = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()


class PlaceSuggestionsSerializer(serializers.Serializer):
    places = serializers.ListField(
        child=serializers.CharField(), help_text="Names to use as `origin` or `destination`, best match first."
    )


class LocalTimeSerializer(serializers.Serializer):
    time = serializers.DateTimeField(help_text="With the UTC offset of the place it refers to.")
    zone = serializers.CharField()


class CheckpointSerializer(serializers.Serializer):
    mile = serializers.FloatField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    eta = LocalTimeSerializer()
    wind_mph = serializers.FloatField(allow_null=True, help_text="Sustained wind, which sets the risk.")
    gust_mph = serializers.FloatField(allow_null=True, help_text="For information only.")
    rain_in_hr = serializers.FloatField(allow_null=True)
    snow_in_hr = serializers.FloatField(allow_null=True)
    risk = serializers.ChoiceField(RISK_LABELS)
    risk_level = serializers.IntegerField(allow_null=True, help_text=RISK_LEVEL_HELP)


class MilesByRiskSerializer(serializers.Serializer):
    low = serializers.IntegerField()
    moderate = serializers.IntegerField()
    high = serializers.IntegerField()
    severe = serializers.IntegerField()
    no_travel = serializers.IntegerField()
    unknown = serializers.IntegerField()


class RouteSerializer(serializers.Serializer):
    id = serializers.CharField(help_text="A is the fastest route.")
    rank = serializers.IntegerField(help_text="1 is the best by safety, then time.")
    roads = serializers.ListField(child=serializers.CharField())
    distance_miles = serializers.FloatField()
    duration_minutes = serializers.IntegerField()
    arrival = LocalTimeSerializer()
    can_travel = serializers.BooleanField(
        allow_null=True, help_text="False if any part is No Travel; null if missing weather leaves it undecided."
    )
    average_risk = serializers.FloatField(allow_null=True, help_text="0 to 4, weighted by miles.")
    worst_risk = serializers.ChoiceField(RISK_LABELS)
    miles_by_risk = MilesByRiskSerializer()
    checkpoints = CheckpointSerializer(many=True)
    geometry = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        help_text="[lat, lon] pairs.",
    )


class RecommendationSerializer(serializers.Serializer):
    route_id = serializers.CharField(allow_null=True)
    can_travel = serializers.BooleanField(allow_null=True)
    reason = serializers.CharField()


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = LocalTimeSerializer()
    load_lb = serializers.FloatField()
    checkpoint_miles = serializers.IntegerField()
    routing_engine = serializers.CharField()
    recommendation = RecommendationSerializer()
    routes = RouteSerializer(many=True, help_text="Best first.")
    heatmap_points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        help_text="[lat, lon] pairs to send to `heatmap`.",
    )
    warnings = serializers.ListField(child=serializers.CharField())


class HeatmapPointSerializer(serializers.Serializer):
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    wind_mph = serializers.ListField(child=serializers.FloatField(allow_null=True))
    rain_in_hr = serializers.ListField(child=serializers.FloatField(allow_null=True))
    snow_in_hr = serializers.ListField(child=serializers.FloatField(allow_null=True))
    risk_level = serializers.ListField(child=serializers.IntegerField(allow_null=True), help_text=RISK_LEVEL_HELP)


class HeatmapSerializer(serializers.Serializer):
    start = LocalTimeSerializer()
    hours = serializers.ListField(child=serializers.IntegerField())
    points = HeatmapPointSerializer(many=True, help_text="Each list has one value per hour.")
    warnings = serializers.ListField(child=serializers.CharField())
