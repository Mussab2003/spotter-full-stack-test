"""Place names to coordinates (Photon), and coordinates to time zones (offline)."""

import threading
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo

from django.conf import settings
from timezonefinder import TimezoneFinder

from common.cache import SharedCache

from .http import PlaceNotFoundError, ProviderError, request_json

_cache = SharedCache("place", seconds=24 * 3600)
_suggestions = SharedCache("suggestions", seconds=24 * 3600)

MAX_SUGGESTIONS = 5
# Suggestions are for US trucking, so they leave out other continents, and counties and
# states, which are too large to drive to. A typed place can still be anywhere.
SUGGESTION_FILTER = {
    "bbox": "-170,14,-50,72",
    "layer": ["house", "street", "locality", "district", "city"],
}

_finder_lock = threading.Lock()


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


def geocode(text: str) -> Place:
    key = _key(text)
    place = _cache.get(key)
    if place is None:
        places = _search(text, {"limit": 1}, timeout=(5, 10))
        if not places:
            raise PlaceNotFoundError(text)
        place = places[0]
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
        # A few spares, because places with the same name are shown once.
        options = {"limit": MAX_SUGGESTIONS + 3, **SUGGESTION_FILTER}
        found: dict[str, Place] = {}
        for place in _search(text, options, timeout=(2, 4), max_wait=0):
            found.setdefault(place.name.removesuffix(", United States"), place)
        names = list(found)[:MAX_SUGGESTIONS]
        _cache.set_many({_key(name): found[name] for name in names})
        _suggestions.set(key, names)
    return names


def _key(text: str) -> str:
    return " ".join(text.lower().split())


def _search(text: str, options: dict, **limits) -> list[Place]:
    params = {"q": text, "lang": "en", **options}
    _, body = request_json("GET", f"{settings.PHOTON_URL}/api/", params=params, **limits)
    try:
        return [_place(feature, text) for feature in body["features"]]
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ProviderError("Unexpected geocoder response") from error


def _place(feature: dict, text: str) -> Place:
    lon, lat = feature["geometry"]["coordinates"]
    details = feature["properties"]
    # Most addresses have no name of their own.
    address = " ".join(filter(None, (details.get("housenumber"), details.get("street"))))
    names = [details.get("name") or address, *(details.get(k) for k in ("city", "state", "country"))]
    return Place(", ".join(dict.fromkeys(n for n in names if n)) or text, lat, lon)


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
