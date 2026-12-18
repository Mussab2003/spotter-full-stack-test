"""One error format for the whole API: {"error": {"code", "message", "field"}}."""

import logging

from django.http import JsonResponse
from rest_framework import exceptions, status, views
from rest_framework.response import Response

logger = logging.getLogger(__name__)


class ApiError(exceptions.APIException):
    """An expected failure. `field` names the input to fix, if there is one."""

    def __init__(self, message: str | None = None, field: str | None = None):
        super().__init__(message)
        self.field = field


def error_body(code: str, message: str, field: str | None = None) -> dict:
    return {"error": {"code": code, "message": message, "field": field}}


def exception_handler(error, context):
    """Render every error as {"error": {"code", "message", "field"}}."""
    response = views.exception_handler(error, context)
    if response is None:
        logger.error("Unhandled error", exc_info=error)
        return Response(
            error_body("internal_error", "Something went wrong on our side. Please try again."),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if isinstance(error, exceptions.ValidationError):
        response.data = error_body("invalid_input", *_first_problem(error.detail))
    elif isinstance(error, exceptions.Throttled):
        response.data = error_body("rate_limited", "Too many requests. Please wait a moment and try again.")
    else:
        response.data = error_body(error.get_codes(), str(error.detail), getattr(error, "field", None))
    return response


def _first_problem(detail) -> tuple[str, str | None]:
    """The first message, and the field it belongs to."""
    field = None
    while isinstance(detail, (dict, list)):
        if isinstance(detail, dict):
            key, detail = next(iter(detail.items()))
            field = field or (None if key == "non_field_errors" else key)
        else:
            detail = detail[0]
    return str(detail), field


def not_found(request, exception):
    return JsonResponse(error_body("not_found", "There is nothing at this address."), status=404)


def server_error(request):
    return JsonResponse(error_body("internal_error", "Something went wrong on our side."), status=500)
