"""Place names to coordinates, with a backup service, and coordinates to time zones (offline)."""

import logging
import threading
from collections.abc import Callable
from functools import lru_cache
from zoneinfo import ZoneInfo

from timezonefinder import TimezoneFinder

from common.cache import SharedCache

from .geocoders import MAX_SUGGESTIONS, Geocoder, PhotonGeocoder, Place, TomTomGeocoder
from .http import PlaceNotFoundError, ProviderError, ProviderUnavailableError
from .pauses import Pauses

logger = logging.getLogger(__name__)

# Best first. The next one is asked only when the one before it fails.
GEOCODERS = (PhotonGeocoder(), TomTomGeocoder())
pauses = Pauses(seconds=5 * 60)  # longer than for routes, because each letter typed can be a search

_cache = SharedCache("place", seconds=24 * 3600)
_suggestions = SharedCache("suggestions", seconds=24 * 3600)
_finder_lock = threading.Lock()


def geocode(text: str) -> Place:
    key = _key(text)
    place = _cache.get(key)
    if place is None:
        geocoder, place = _ask(lambda geocoder: geocoder.find(text))
        if place is None:
            raise PlaceNotFoundError(text)
        if geocoder.may_be_cached:
            _cache.set(key, place)
    return place


def suggest(text: str) -> list[str]:
    """Names of places that match what has been typed so far.

    Each place is remembered under its name, so planning a trip with a suggestion
    uses that exact place, without another search.
    """
    key = _key(text)
    names = _suggestions.get(key)
    if names is None:
        geocoder, places = _ask(lambda geocoder: geocoder.suggest(text))
        found: dict[str, Place] = {}
        for place in places:
            found.setdefault(place.short_name, place)
        names = list(found)[:MAX_SUGGESTIONS]
        if geocoder.may_be_cached:
            _cache.set_many({_key(name): found[name] for name in names})
            _suggestions.set(key, names)
    return names


def _ask[T](question: Callable[[Geocoder], T]) -> tuple[Geocoder, T]:
    """The first answer, and who gave it. Finding nothing is an answer, not a failure."""
    for geocoder in pauses.last(g for g in GEOCODERS if g.can_handle()):
        try:
            return geocoder, question(geocoder)
        except ProviderUnavailableError as error:
            logger.warning("%s is unavailable (%s); trying the next place search", geocoder.name, error)
            pauses.pause(geocoder)
        except ProviderError as error:
            logger.warning("%s failed (%s); trying the next place search", geocoder.name, error)
    raise ProviderError("Every place search failed")


def _key(text: str) -> str:
    return " ".join(text.lower().split())


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


@lru_cache(maxsize=20_000)
def _timezone_name(lat: float, lon: float) -> str:
    with _finder_lock:
        return _finder().timezone_at(lat=lat, lng=lon) or "UTC"


def warm_up() -> None:
    """Load the time zone map now; it takes about 2 seconds, which the first trip would wait for."""
    _timezone_name(0.0, 0.0)


def timezone_at(lat: float, lon: float) -> ZoneInfo:
    return ZoneInfo(_timezone_name(round(lat, 3), round(lon, 3)))
