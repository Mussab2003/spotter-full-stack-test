"""Shared HTTP handling for the third-party APIs."""

import logging
import time
from http.cookiejar import DefaultCookiePolicy

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

USER_AGENT = "truck-route-planner/0.1"
MAX_RATE_LIMIT_WAIT = 20  # seconds; a longer wait is worse than a partial answer


def _new_session() -> requests.Session:
    """Keeps connections open between requests, which saves a handshake on each one.

    Every thread shares it, so it must hold no state: cookies are refused, and
    headers are passed with each request instead of being set here.
    """
    session = requests.Session()
    session.mount("https://", HTTPAdapter(pool_maxsize=32))
    session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    return session


session = _new_session()


class ProviderError(Exception):
    """A third-party service failed or sent something unusable."""


class ProviderUnavailableError(ProviderError):
    """The service is down, over its limit, or refusing our key. Other trips would fail too."""


class NoRouteError(Exception):
    """The routing service works, but no road connects the two places."""


class PlaceNotFoundError(Exception):
    """The geocoder has no match for the text."""


def request_json(
    method: str,
    url: str,
    *,
    accept=(200,),
    timeout=(5, 30),
    max_wait=MAX_RATE_LIMIT_WAIT,
    headers: dict[str, str] | None = None,
    **kwargs,
):
    """Return (status, parsed JSON), retrying once after a dropped connection or short rate limit.

    Errors name the URL without its parameters, and `from None` hides the original
    message, because both can contain an API key that must not reach the logs.
    """
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    for attempt in (1, 2):
        try:
            response = session.request(method, url, timeout=timeout, headers=headers, **kwargs)
        except requests.ConnectionError as error:
            # A server that never picked up is likely down, so a second wait would be wasted.
            if attempt == 2 or isinstance(error, requests.ConnectTimeout):
                raise ProviderUnavailableError(f"Could not reach {url}") from None
            continue
        except requests.RequestException as error:
            raise ProviderUnavailableError(f"{url} failed: {type(error).__name__}") from None
        wait = _rate_limit_wait(response, max_wait)
        if attempt == 2 or wait is None:
            break
        time.sleep(wait)
    if response.status_code not in accept:
        logger.warning("%s returned %s: %.200s", url, response.status_code, response.text)
        unavailable = response.status_code in (401, 403, 408, 429) or response.status_code >= 500
        kind = ProviderUnavailableError if unavailable else ProviderError
        raise kind(f"{url} returned HTTP {response.status_code}")
    try:
        return response.status_code, response.json()
    except ValueError as error:
        raise ProviderError(f"{url} did not return JSON") from error


def _rate_limit_wait(response, max_wait: float) -> float | None:
    """Seconds until a rate-limited request is worth repeating, if that is soon."""
    if response.status_code != 429:
        return None
    try:
        wait = float(response.headers["Retry-After"])
    except (KeyError, ValueError):
        return None
    return wait + 0.5 if 0 <= wait <= max_wait else None
