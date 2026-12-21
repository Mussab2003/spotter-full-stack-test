"""Limits on body size and request rate."""

import logging

from redis.exceptions import RedisError
from rest_framework import exceptions, parsers, status, throttling

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 20_000  # a heatmap request can list 450 points


class BodyTooLarge(exceptions.APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_code = "body_too_large"
    default_detail = "The request body is too large."


class SmallJSONParser(parsers.JSONParser):
    """Refuses a large body before reading it; DRF itself sets no limit."""

    def parse(self, stream, media_type=None, parser_context=None):
        # The server never hands over more bytes than this header promises.
        if int(parser_context["request"].META.get("CONTENT_LENGTH") or 0) > MAX_BODY_BYTES:
            raise BodyTooLarge
        return super().parse(stream, media_type, parser_context)


class ClientRateThrottle(throttling.SimpleRateThrottle):
    """Limits each IP address, mainly to protect the free services behind us."""

    scope = "client"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except RedisError:
            logger.warning("Redis is unavailable, so rate limits are off")
            return True


class SuggestionRateThrottle(ClientRateThrottle):
    """A limit of its own, so that typing never uses up the searches."""

    scope = "suggestions"
