"""Thin endpoints: check the input, call the service, present the result."""

import logging

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from common.limits import SuggestionRateThrottle
from providers.geocoding import suggest
from providers.http import NoRouteError, ProviderError

from .exceptions import NoRoute, ServiceUnavailable
from .heatmap import build_heatmap
from .presenters import present_heatmap, present_plan
from .serializers import (
    ErrorSerializer,
    HeatmapRequestSerializer,
    HeatmapSerializer,
    PlaceQuerySerializer,
    PlaceSuggestionsSerializer,
    PlanSerializer,
    TripRequestSerializer,
)
from .services import plan_trip

logger = logging.getLogger(__name__)

EXAMPLE = OpenApiExample(
    "Dallas to Denver",
    request_only=True,
    value={
        "origin": "Dallas, TX",
        "destination": "Denver, CO",
        "departure": "2027-01-15T06:00",
        "load_lb": 38000,
        "checkpoint_miles": 25,
    },
)
INPUT_ERRORS = {
    400: OpenApiResponse(ErrorSerializer, "The input is invalid; `field` names the part to fix."),
    429: OpenApiResponse(ErrorSerializer, "Too many requests from this client."),
}
ROUTE_ERRORS = {
    422: OpenApiResponse(ErrorSerializer, "No road connects the places."),
    502: OpenApiResponse(ErrorSerializer, "Every map service failed."),
}


class PlacesView(APIView):
    throttle_classes = [SuggestionRateThrottle]

    @extend_schema(
        operation_id="suggest_places",
        summary="Suggest North American places while the user types",
        parameters=[PlaceQuerySerializer],
        responses={
            200: PlaceSuggestionsSerializer,
            **INPUT_ERRORS,
            502: OpenApiResponse(ErrorSerializer, "The place search failed."),
        },
        tags=["trips"],
    )
    def get(self, request):
        serializer = PlaceQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            return Response({"places": suggest(serializer.validated_data["q"])})
        except ProviderError as error:
            logger.warning("Place suggestions failed: %s", error)
            raise ServiceUnavailable from None


class PlanView(APIView):
    @extend_schema(
        operation_id="plan_trip",
        summary="Compare up to three routes by weather risk and travel time",
        request=TripRequestSerializer,
        responses={200: PlanSerializer, **INPUT_ERRORS, **ROUTE_ERRORS},
        examples=[EXAMPLE],
        tags=["trips"],
    )
    def post(self, request):
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(present_plan(plan_trip(serializer.to_trip())))
        except NoRouteError:
            raise NoRoute from None
        except ProviderError as error:
            logger.error("A third-party service failed: %s", error)
            raise ServiceUnavailable from None


class HeatmapView(APIView):
    @extend_schema(
        operation_id="trip_heatmap",
        summary="Hourly risk along the corridor for 48 hours after departure",
        description="Call it after `plan`, with the points and departure from that answer.",
        request=HeatmapRequestSerializer,
        responses={200: HeatmapSerializer, **INPUT_ERRORS},
        tags=["trips"],
    )
    def post(self, request):
        serializer = HeatmapRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(present_heatmap(build_heatmap(serializer.to_trip())))
