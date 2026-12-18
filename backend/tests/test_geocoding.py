import pytest

from providers import geocoding
from providers.http import PlaceNotFoundError


def test_geocoder_without_a_match(monkeypatch):
    monkeypatch.setattr(geocoding, "request_json", lambda *args, **kwargs: (200, {"features": []}))
    with pytest.raises(PlaceNotFoundError):
        geocoding.geocode("zzzz")
