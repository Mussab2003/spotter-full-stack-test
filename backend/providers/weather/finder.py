"""Collects forecasts from the first provider, and fills any gaps from the next ones."""

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from common.cache import SharedCache
from common.threads import map_in_threads
from core.geometry import Point
from core.weather import HourlyForecast
from providers.http import ProviderError, ProviderUnavailableError
from providers.pauses import Pauses

from .base import WeatherProvider

logger = logging.getLogger(__name__)

Forecasts = dict[Point, HourlyForecast]


@dataclass(frozen=True)
class FoundForecasts:
    forecasts: Forecasts  # places without any forecast are absent
    used_backup: bool


def snap(point: Point, degrees: float) -> Point:
    return tuple(round(round(v / degrees) * degrees, 4) for v in point)


class ForecastFinder:
    """Unlike routes, forecasts from different providers can be mixed in one trip.

    They measure the same things in the same units, so when a provider fails for
    some places, only those places are asked of the next one.
    """

    def __init__(self, providers: Sequence[WeatherProvider]):
        self._providers = tuple(providers)
        self.pauses = Pauses()
        self._cache = SharedCache("forecast", seconds=30 * 60, version=2)
        # Kept briefly, so the better forecast returns soon after an outage.
        self._backup_cache = SharedCache("forecast-backup", seconds=5 * 60)

    def find(self, places: set[Point], first: date, last: date) -> FoundForecasts:
        found = self._cached(self._cache, places, first, last)
        from_backup = self._cached(self._backup_cache, places - found.keys(), first, last)
        for provider in self.pauses.last(self._providers):
            missing = places - found.keys() - from_backup.keys()
            if not missing:
                break
            fetched = self._fetch(provider, missing, first, last)
            is_main = provider is self._providers[0]
            (found if is_main else from_backup).update(fetched)
            cache = self._cache if is_main else self._backup_cache
            cache.set_many({place: (first, last, forecast) for place, forecast in fetched.items()})
        return FoundForecasts(found | from_backup, used_backup=bool(from_backup))

    @staticmethod
    def _cached(cache: SharedCache, places: Iterable[Point], first: date, last: date) -> Forecasts:
        return {
            place: forecast
            for place, (cached_first, cached_last, forecast) in cache.get_many(places).items()
            if cached_first <= first and cached_last >= last
        }

    def _fetch(self, provider: WeatherProvider, places: set[Point], first: date, last: date) -> Forecasts:
        """Everything this provider can give. Failures leave gaps instead of raising."""
        sharing: dict[Point, list[Point]] = {}
        for place in sorted(places):
            asked = snap(place, provider.share_degrees) if provider.share_degrees else place
            sharing.setdefault(asked, []).append(place)
        asked = list(sharing)
        batches = [asked[i : i + provider.batch_size] for i in range(0, len(asked), provider.batch_size)]
        outages: list[ProviderUnavailableError] = []

        def fetch_batch(batch: list[Point]) -> list[HourlyForecast | None]:
            if not outages:  # don't queue hundreds of requests to a service that is down
                try:
                    return provider.fetch(batch, first, last)
                except ProviderUnavailableError as error:
                    outages.append(error)
                except ProviderError as error:
                    logger.warning("%s failed for %d places: %s", provider.name, len(batch), error)
            return [None] * len(batch)

        results = map_in_threads(fetch_batch, batches, provider.workers)
        if outages:
            self.pauses.pause(provider)
            logger.warning("%s is unavailable (%s); trying the next provider", provider.name, outages[0])
        return {
            place: forecast
            for batch, forecasts in zip(batches, results)
            for asked, forecast in zip(batch, forecasts)
            if forecast is not None
            for place in sharing[asked]
        }
