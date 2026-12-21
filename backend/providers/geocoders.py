"""The companies that turn text into places. `geocoding.py` tries them in order."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from difflib import SequenceMatcher
from urllib.parse import quote

from django.conf import settings

from common.threads import map_in_threads

from . import http

COUNTRY_SUFFIX = ", United States"
MAX_SUGGESTIONS = 5
AIRPORTS = "7383"  # TomTom's category number


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float

    @property
    def short_name(self) -> str:
        return self.name.removesuffix(COUNTRY_SUFFIX)


class Geocoder(ABC):
    """One company's place search. Both methods raise ProviderError when it fails."""

    name: str
    may_be_cached = True  # some companies' terms forbid keeping their answers on a server

    def can_handle(self) -> bool:
        """False skips this company without calling it, such as when it has no key."""
        return True

    @abstractmethod
    def find(self, text: str) -> Place | None:
        """The best match anywhere in the world."""

    @abstractmethod
    def suggest(self, text: str) -> list[Place]:
        """Places in North America that match unfinished text. Counties and states are too large to drive to."""


class PhotonGeocoder(Geocoder):
    """OpenStreetMap places from a free public server."""

    name = "photon"

    def find(self, text: str) -> Place | None:
        return next(iter(self._search(text, {"limit": 1}, timeout=(2, 8))), None)

    def suggest(self, text: str) -> list[Place]:
        options = {
            "limit": MAX_SUGGESTIONS + 3,  # a few spares, because places with the same name are shown once
            "bbox": "-170,14,-50,72",
            "layer": ["house", "street", "locality", "district", "city"],
        }
        return self._search(text, options, timeout=(1, 4), max_wait=0)

    def _search(self, text: str, options: dict, **limits) -> list[Place]:
        params = {"q": text, "lang": "en", **options}
        _, body = http.request_json("GET", f"{settings.PHOTON_URL}/api/", params=params, **limits)
        try:
            return [self._place(feature, text) for feature in body["features"]]
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise http.ProviderError("Unexpected Photon response") from error

    @staticmethod
    def _place(feature: dict, text: str) -> Place:
        lon, lat = feature["geometry"]["coordinates"]
        details = feature["properties"]
        # Most addresses have no name of their own.
        name = details.get("name") or _join(" ", details.get("housenumber"), details.get("street"))
        return Place(_join(", ", name, *map(details.get, ("city", "state", "country"))) or text, lat, lon)


class TomTomGeocoder(Geocoder):
    """The backup. It uses the same key as TomTom's routes."""

    name = "tomtom"
    may_be_cached = False  # clause 11.4 of https://developer.tomtom.com/terms-and-conditions

    def can_handle(self) -> bool:
        return bool(settings.TOMTOM_API_KEY)

    def find(self, text: str) -> Place | None:
        # The address lookup is the most reliable, but it does not know landmarks.
        for result in self._ask("geocode", text, limit=1):
            if result.get("matchConfidence", {}).get("score", 0) >= 0.9:
                return self._place(result)
        # Less tolerance for typing mistakes, or nonsense would match a random town.
        landmarks = self._ask("search", text, limit=1, maxFuzzyLevel=1)
        return self._place(landmarks[0]) if landmarks else None

    def suggest(self, text: str) -> list[Place]:
        area = {"typeahead": "true", "countrySet": "US,CA,MX", "limit": MAX_SUGGESTIONS + 3}
        other_kinds = {"idxSet": "POI,PAD,Addr,Str", "maxFuzzyLevel": 1}
        if text.lower().endswith("airport"):  # or taxi firms and hotels come before the airport itself
            other_kinds = {"idxSet": "POI", "categorySet": AIRPORTS, "maxFuzzyLevel": 2}
        # Asked separately, because a mixed list can leave out the city that was meant.
        jobs = (
            lambda: self._ask("search", text, idxSet="Geo", entityTypeSet="Municipality", maxFuzzyLevel=2, **area),
            lambda: self._ask("search", text, **other_kinds, **area),
        )
        cities, others = map_in_threads(lambda job: job(), jobs, workers=2)
        typed = text.split(",")[0].strip().lower()
        likeness = {place: _likeness(typed, place) for place in map(self._place, cities)}
        close = [place for place in likeness if likeness[place] >= 0.8]
        return sorted(close, key=likeness.get, reverse=True) + [self._place(result) for result in others]

    def _ask(self, service: str, text: str, **options) -> list[dict]:
        _, body = http.request_json(
            "GET",
            f"{settings.TOMTOM_URL}/search/2/{service}/{quote(text, safe='')}.json",
            params={"key": settings.TOMTOM_API_KEY, "language": "en-US", **options},
            timeout=(2, 5),
            max_wait=2,
        )
        if not isinstance(body, dict) or not isinstance(body.get("results"), list):
            raise http.ProviderError("Unexpected TomTom response")
        return body["results"]

    @staticmethod
    def _place(result: dict) -> Place:
        try:
            address, position = result["address"], result["position"]
            name = result.get("poi", {}).get("name") or _join(" ", *map(address.get, ("streetNumber", "streetName")))
            area = map(address.get, ("municipality", "countrySubdivisionName", "country"))
            label = _join(", ", name, *area) or address["freeformAddress"]
            return Place(label, position["lat"], position["lon"])
        except (KeyError, TypeError, AttributeError) as error:
            raise http.ProviderError("Unexpected TomTom response") from error


def _likeness(typed: str, place: Place) -> float:
    """2 for the exact city name, 1 for the start of it, and less for each typing mistake."""
    city = place.name.split(",")[0].lower()
    return 2 if city == typed else SequenceMatcher(None, typed, city[: len(typed)]).ratio()


def _join(separator: str, *parts: str | None) -> str:
    """Leaves out missing and repeated parts."""
    return separator.join(dict.fromkeys(part for part in parts if part))
