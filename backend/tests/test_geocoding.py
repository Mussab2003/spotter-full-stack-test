import pytest
from django.test import Client

from common.limits import SuggestionRateThrottle
from providers import geocoding
from providers.http import PlaceNotFoundError, ProviderError


def feature(lat=32.8, lon=-96.8, **details):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": {"country": "United States", **details}}


def photon(monkeypatch, *features):
    """Answer every search with these places, and record what was asked."""
    asked = []

    def fake(method, url, params, **kwargs):
        asked.append(params)
        return 200, {"features": list(features)}

    monkeypatch.setattr(geocoding, "request_json", fake)
    return asked


def places(query):
    return Client().get("/api/v1/trips/places", {"q": query})


def test_geocoder_without_a_match(monkeypatch):
    photon(monkeypatch)
    with pytest.raises(PlaceNotFoundError):
        geocoding.geocode("zzzz")


def test_suggestions_name_cities_landmarks_and_addresses_once(monkeypatch):
    photon(
        monkeypatch,
        feature(name="Dallas", state="Texas"),
        feature(name="Dallas", state="Texas", lat=1),
        feature(name="White House", housenumber="1600", street="Pennsylvania Avenue", city="Washington"),
        feature(housenumber="1600", street="Elm Street", city="Dallas", state="Texas"),
    )
    assert places("dal").json() == {
        "places": ["Dallas, Texas", "White House, Washington", "1600 Elm Street, Dallas, Texas"]
    }


def test_a_chosen_suggestion_is_that_exact_place_without_another_search(monkeypatch):
    asked = photon(monkeypatch, feature(name="Springfield", state="Ohio", lat=39.9, lon=-83.8))
    [name] = geocoding.suggest("springf")
    assert geocoding.geocode(name) == geocoding.Place("Springfield, Ohio, United States", 39.9, -83.8)
    geocoding.suggest("  SPRINGF ")  # the same text, so it comes from the cache
    assert len(asked) == 1


def test_at_most_five_suggestions(monkeypatch):
    photon(monkeypatch, *(feature(name=f"Town {i}") for i in range(8)))
    assert len(geocoding.suggest("town")) == 5


@pytest.mark.parametrize("query", ["", "x", "x" * 201])
def test_a_bad_query_is_refused(query):
    response = places(query)
    assert response.status_code == 400 and response.json()["error"]["field"] == "q"


def test_a_failed_search_is_reported(monkeypatch):
    def down(*args, **kwargs):
        raise ProviderError("down")

    monkeypatch.setattr(geocoding, "request_json", down)
    assert places("dal").status_code == 502


def test_typing_has_its_own_rate_limit(monkeypatch):
    photon(monkeypatch)
    monkeypatch.setattr(SuggestionRateThrottle, "THROTTLE_RATES", {"suggestions": "2/min"})
    assert [places("dal").status_code for _ in range(3)] == [200, 200, 429]
    assert Client().post("/api/v1/trips/plan", "{}", content_type="application/json").status_code == 400
