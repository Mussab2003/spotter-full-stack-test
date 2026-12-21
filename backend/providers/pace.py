"""Spreads requests out, for services that refuse more than a few per second."""

import threading
import time
from collections import deque

WINDOW_SECONDS = 1.1  # a little over a second, because requests don't all take equally long to arrive


class Pace:
    """Lets `per_second` requests through at once, and makes later ones wait their turn.

    Kept per process. If several worker processes are busy together, a request can
    still be refused, and `request_json` then waits and tries it again.
    """

    def __init__(self, per_second: int):
        self._starts: deque[float] = deque(maxlen=per_second)
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            start = now
            if len(self._starts) == self._starts.maxlen:
                start = max(now, self._starts[0] + WINDOW_SECONDS)
            self._starts.append(start)
        if start > now:
            time.sleep(start - now)
