import pytest
from django.test import Client

from common.limits import SuggestionRateThrottle
from providers import geocoding, http
from providers.http import PlaceNotFoundError, ProviderError, ProviderUnavailableError


def feature(lat=32.8, lon=-96.8, **details):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": {"country": "United States", **details}}


def photon(monkeypatch, *features):
    """Answer every search with these places, and record what was asked."""
    asked = []

    def fake(method, url, params, **kwargs):
        asked.append(params)
        return 200, {"features": list(features)}

    monkeypatch.setattr(http, "request_json", fake)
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

    monkeypatch.setattr(http, "request_json", down)
    assert places("dal").status_code == 502


def test_typing_has_its_own_rate_limit(monkeypatch):
    photon(monkeypatch)
    monkeypatch.setattr(SuggestionRateThrottle, "THROTTLE_RATES", {"suggestions": "2/min"})
    assert [places("dal").status_code for _ in range(3)] == [200, 200, 429]
    assert Client().post("/api/v1/trips/plan", "{}", content_type="application/json").status_code == 400


# --- TomTom, the backup


def tomtom_result(score=1.0, poi=None, **address):
    address = {"country": "United States", "freeformAddress": "somewhere", **address}
    return {
        "address": address,
        "position": {"lat": 39.7, "lon": -105.0},
        "matchConfidence": {"score": score},
        **({"poi": {"name": poi}} if poi else {}),
    }


@pytest.fixture
def photon_is_down(monkeypatch, settings):
    """Photon fails, and TomTom answers with `results[service]`. Returns those and the calls."""
    settings.TOMTOM_API_KEY = "key"
    results, calls = {}, []

    def fake(method, url, params, **kwargs):
        calls.append(url)
        if "tomtom" not in url:
            raise ProviderUnavailableError("down")
        service = url.split("/search/2/")[1].split("/")[0]
        return 200, {"results": results.get(params.get("idxSet", service), [])}

    monkeypatch.setattr(http, "request_json", fake)
    return results, calls


def test_the_backup_finds_places_and_the_failed_service_rests(photon_is_down):
    results, calls = photon_is_down
    results["geocode"] = [tomtom_result(municipality="Denver", countrySubdivisionName="Colorado")]
    for _ in range(2):  # asked again, because TomTom's answers may not be stored
        assert geocoding.geocode("Denver, CO") == geocoding.Place("Denver, Colorado, United States", 39.7, -105.0)
    assert ["tomtom" in url for url in calls] == [False, True, True]
    assert "Denver%2C%20CO" in calls[1]


def test_the_backup_finds_landmarks_but_not_nonsense(photon_is_down):
    results, _ = photon_is_down
    results["geocode"] = [tomtom_result(score=0.77, streetName="Spring House Road")]
    results["search"] = [tomtom_result(poi="The White House", municipality="Washington")]
    assert geocoding.geocode("White House").short_name == "The White House, Washington"
    results.clear()
    with pytest.raises(PlaceNotFoundError):
        geocoding.geocode("zzqqxx")


def test_the_backup_suggests_matching_cities_first(photon_is_down):
    results, _ = photon_is_down
    results["Geo"] = [
        tomtom_result(municipality="Aurora", countrySubdivisionName="Colorado"),
        tomtom_result(municipality="Denver", countrySubdivisionName="Colorado"),
    ]
    results["POI,PAD,Addr,Str"] = [
        tomtom_result(poi="Denver Zoo", municipality="Denver"),
        tomtom_result(streetNumber="12", streetName="Denver Road", municipality="Boise"),
    ]
    assert places("Denver, C").json() == {"places": ["Denver, Colorado", "Denver Zoo, Denver", "12 Denver Road, Boise"]}


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Denver, C", ["Denver, Colorado", "Denver City, Texas"]),  # the finished name comes first
        ("dever", ["Denver City, Texas", "Denver, Colorado"]),
        ("dallas", []),
    ],
)
def test_the_backup_allows_typing_mistakes_in_cities(photon_is_down, typed, expected):
    results, _ = photon_is_down
    results["Geo"] = [
        tomtom_result(municipality="Denver City", countrySubdivisionName="Texas"),
        tomtom_result(municipality="Denver", countrySubdivisionName="Colorado"),
    ]
    assert places(typed).json() == {"places": expected}


def test_the_backup_suggests_airports_not_businesses_named_after_them(photon_is_down):
    results, _ = photon_is_down
    results["POI,PAD,Addr,Str"] = [tomtom_result(poi="Ohare Airport Taxi")]
    results["POI"] = [tomtom_result(poi="Chicago O'Hare International Airport")]
    assert places("ohare airport").json() == {"places": ["Chicago O'Hare International Airport"]}


def test_an_unexpected_backup_reply_is_reported(photon_is_down):
    results, _ = photon_is_down
    results["geocode"] = [{"matchConfidence": {"score": 1}}]
    with pytest.raises(ProviderError):
        geocoding.geocode("Denver")
