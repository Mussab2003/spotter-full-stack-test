"""Why a trip cannot be planned, as API errors."""

from rest_framework import status

from common.errors import ApiError


class InvalidTrip(ApiError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_input"


class NoRoute(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "no_route"
    default_detail = "No drivable route connects these places."


class ServiceUnavailable(ApiError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "service_unavailable"
    default_detail = "A map service is not responding. Try again shortly."
