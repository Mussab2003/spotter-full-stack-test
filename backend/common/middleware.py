"""Request IDs, one access-log line per request, and the health check."""

import logging
import re
import time
import uuid
from contextvars import ContextVar

from django.http import JsonResponse

logger = logging.getLogger("access")

HEADER = "X-Request-ID"
HEALTH_PATH = "/health"
_request_id: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = _request_id.get()
        return True


class RequestLogMiddleware:
    """Tags every log line and response with an ID, so one request can be traced."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        given = request.headers.get(HEADER, "")
        # Only a plain ID is accepted: anything else could forge log lines.
        request_id = given if re.fullmatch(r"[\w-]{8,64}", given, re.ASCII) else uuid.uuid4().hex
        token = _request_id.set(request_id)
        started = time.perf_counter()
        try:
            response = self.get_response(request)
            response[HEADER] = request_id
            if request.path != HEALTH_PATH:
                milliseconds = (time.perf_counter() - started) * 1000
                logger.info("%s %r %s %.0fms", request.method, request.path, response.status_code, milliseconds)
            return response
        finally:
            _request_id.reset(token)


class HealthCheckMiddleware:
    """Answers before the host and HTTPS checks, which load balancers' probes would fail.

    It does not test third parties: restarting this app cannot fix an outage elsewhere.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == HEALTH_PATH:
            return JsonResponse({"status": "ok"})
        return self.get_response(request)
