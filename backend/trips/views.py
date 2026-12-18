"""Thin endpoints: check the input, call the service, present the result."""

import logging

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from providers.http import NoRouteError, ProviderError

from .exceptions import NoRoute, ServiceUnavailable
from .heatmap import build_heatmap
from .presenters import present_heatmap, present_plan
from .serializers import ErrorSerializer, HeatmapSerializer, PlanSerializer, TripRequestSerializer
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
ERRORS = {
    400: OpenApiResponse(ErrorSerializer, "The input is invalid; `field` names the part to fix."),
    422: OpenApiResponse(ErrorSerializer, "No road connects the places."),
    429: OpenApiResponse(ErrorSerializer, "Too many requests from this client."),
    502: OpenApiResponse(ErrorSerializer, "Every map service failed."),
}


class TripView(APIView):
    """Both endpoints take the same trip and fail in the same ways."""

    def run(self, request, build, present) -> Response:
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(present(build(serializer.to_trip())))
        except NoRouteError:
            raise NoRoute from None
        except ProviderError as error:
            logger.error("A third-party service failed: %s", error)
            raise ServiceUnavailable from None


class PlanView(TripView):
    @extend_schema(
        operation_id="plan_trip",
        summary="Compare up to three routes by weather risk and travel time",
        request=TripRequestSerializer,
        responses={200: PlanSerializer, **ERRORS},
        examples=[EXAMPLE],
        tags=["trips"],
    )
    def post(self, request):
        return self.run(request, plan_trip, present_plan)


class HeatmapView(TripView):
    @extend_schema(
        operation_id="trip_heatmap",
        summary="Hourly risk along the corridor for 48 hours after departure",
        description="Call it after `plan` with the same body, whose routes and forecasts it reuses.",
        request=TripRequestSerializer,
        responses={200: HeatmapSerializer, **ERRORS},
        examples=[EXAMPLE],
        tags=["trips"],
    )
    def post(self, request):
        return self.run(request, build_heatmap, present_heatmap)
