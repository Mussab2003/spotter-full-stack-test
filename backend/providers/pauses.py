"""Remembers which providers just failed, so requests don't keep waiting on them."""

import time
from collections.abc import Iterable

PAUSE_SECONDS = 60


class Pauses:
    """Kept per process: each worker finds out about an outage for itself."""

    def __init__(self, seconds: float = PAUSE_SECONDS):
        self._seconds = seconds
        self._until: dict[str, float] = {}

    def pause(self, provider) -> None:
        self._until[provider.name] = time.monotonic() + self._seconds

    def last[P](self, providers: Iterable[P]) -> list[P]:
        """The same order, but with paused providers at the end as a last resort."""
        now = time.monotonic()
        return sorted(providers, key=lambda p: now < self._until.get(p.name, float("-inf")))

    def clear(self) -> None:
        self._until.clear()
