import traceback
from types import SimpleNamespace

import pytest
import requests

from providers import http


def replies(monkeypatch, *responses):
    """Serve the responses in order and record any waiting."""
    queue, waits = list(responses), []

    def fake(*args, **kwargs):
        response = queue.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(http.session, "request", fake)
    monkeypatch.setattr(http.time, "sleep", waits.append)
    return waits


def response(status, body=None, **headers):
    return SimpleNamespace(status_code=status, headers=headers, text="", json=lambda: body)


OK = response(200, {"ok": True})


def test_a_dropped_connection_is_retried_once(monkeypatch):
    replies(monkeypatch, requests.ConnectionError(), OK)
    assert http.request_json("GET", "x") == (200, {"ok": True})
    replies(monkeypatch, requests.ConnectionError(), requests.ConnectionError())
    with pytest.raises(http.ProviderError):
        http.request_json("GET", "x")


def test_a_short_rate_limit_is_waited_out(monkeypatch):
    waits = replies(monkeypatch, response(429, **{"Retry-After": "7"}), OK)
    assert http.request_json("GET", "x")[0] == 200
    assert waits == [7.5]


@pytest.mark.parametrize("headers", [{"Retry-After": "55"}, {"Retry-After": "soon"}, {}])
def test_a_long_rate_limit_fails_at_once(monkeypatch, headers):
    waits = replies(monkeypatch, response(429, **headers))
    with pytest.raises(http.ProviderError):
        http.request_json("GET", "x")
    assert waits == []


def test_timeouts_and_server_errors_fail(monkeypatch):
    for bad in (requests.Timeout(), requests.ConnectTimeout(), response(500)):
        replies(monkeypatch, bad)
        with pytest.raises(http.ProviderError):
            http.request_json("GET", "x")


@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_limits_and_outages_are_marked_unavailable(monkeypatch, status):
    replies(monkeypatch, response(status))
    with pytest.raises(http.ProviderUnavailableError):
        http.request_json("GET", "x")


@pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout])
def test_api_keys_never_reach_the_logs(monkeypatch, error):
    key = "-".join(["my", "secret"])  # tracebacks quote source lines, so never spell it out
    replies(monkeypatch, error(f"/route?key={key}"), error(f"/route?key={key}"))
    with pytest.raises(http.ProviderError) as caught:
        http.request_json("GET", "https://x", params={"key": key})
    assert key not in "".join(traceback.format_exception(caught.value))


def test_the_shared_session_refuses_cookies():
    assert http.session.cookies.get_policy().is_not_allowed("api.example.com")
