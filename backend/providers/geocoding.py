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
_finder_lock = threading.Lock()


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float


def geocode(text: str) -> Place:
    key = " ".join(text.lower().split())
    place = _cache.get(key)
    if place is None:
        place = _search(text)
        _cache.set(key, place)
    return place


def _search(text: str) -> Place:
    params = {"q": text, "limit": 1, "lang": "en"}
    _, body = request_json("GET", f"{settings.PHOTON_URL}/api/", params=params, timeout=(5, 10))
    try:
        features = body["features"]
        if not features:
            raise PlaceNotFoundError(text)
        lon, lat = features[0]["geometry"]["coordinates"]
        details = features[0]["properties"]
    except (KeyError, TypeError, ValueError) as error:
        raise ProviderError("Unexpected geocoder response") from error
    names = [details.get(k) for k in ("name", "city", "state", "country")]
    return Place(", ".join(dict.fromkeys(n for n in names if n)) or text, lat, lon)


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


@lru_cache(maxsize=20_000)
def _timezone_name(lat: float, lon: float) -> str:
    with _finder_lock:
        return _finder().timezone_at(lat=lat, lng=lon) or "UTC"


def timezone_at(lat: float, lon: float) -> ZoneInfo:
    return ZoneInfo(_timezone_name(round(lat, 3), round(lon, 3)))
