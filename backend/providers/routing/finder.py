"""Tries each routing provider in order until one works."""

import logging
import time
from collections.abc import Sequence

from common.cache import SharedCache
from providers.http import ProviderError, ProviderUnavailableError

from .alternatives import three_routes
from .base import RouteRequest, RouteSet, RoutingProvider

logger = logging.getLogger(__name__)

PAUSE_SECONDS = 60


class RouteFinder:
    """Uses the first provider that succeeds.

    One trip never mixes providers: their travel times are not comparable.
    "No road connects these places" is an answer, not a failure, so it is final.
    """

    def __init__(self, providers: Sequence[RoutingProvider]):
        self._providers = tuple(providers)
        self._paused_until: dict[str, float] = {}
        self._cache = SharedCache("routes", seconds=3600)

    def find(self, request: RouteRequest) -> RouteSet:
        result = self._cache.get(request)
        if result is None:
            result = self._find(request)
            self._cache.set(request, result)
        return result

    def _find(self, request: RouteRequest) -> RouteSet:
        usable = [p for p in self._providers if p.can_handle(request)]
        # A provider that just failed goes last, so trips don't keep waiting on it.
        for provider in sorted(usable, key=self._is_paused):
            try:
                return RouteSet(provider.name, provider.for_trucks, three_routes(provider, request))
            except ProviderUnavailableError as error:
                logger.warning("%s is unavailable (%s); trying the next provider", provider.name, error)
                self._paused_until[provider.name] = time.monotonic() + PAUSE_SECONDS
            except ProviderError as error:
                logger.warning("%s failed for this trip (%s); trying the next provider", provider.name, error)
        raise ProviderError("Every routing provider failed")

    def _is_paused(self, provider: RoutingProvider) -> bool:
        return time.monotonic() < self._paused_until.get(provider.name, float("-inf"))
