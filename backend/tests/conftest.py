import pytest
from django.core.cache import cache

from providers import routing, weather


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """Empty caches, and no test may reach the network."""
    cache.clear()
    routing.route_finder.pauses.clear()
    weather.forecast_finder.pauses.clear()

    def blocked(*args, **kwargs):
        raise AssertionError("A test tried to use the network")

    monkeypatch.setattr("requests.Session.request", blocked)
