"""A named section of the shared cache that can fail without breaking a request."""

import hashlib
import logging
from collections.abc import Callable, Iterable

from django.core.cache import cache
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class SharedCache:
    """Keys can be any value whose repr is stable, such as text, tuples and frozen dataclasses.

    Values are pickled, so the Redis server must be private to this app. Raise
    `version` when a cached class changes shape, so a new release ignores old entries.
    """

    def __init__(self, name: str, seconds: int, version: int = 1):
        self._prefix = f"{name}:{version}"
        self._seconds = seconds

    def get(self, key):
        return self.get_many([key]).get(key)

    def set(self, key, value) -> None:
        self.set_many({key: value})

    def get_many(self, keys: Iterable) -> dict:
        names = {self._name(key): key for key in keys}
        found = self._try(lambda: cache.get_many(names)) or {}
        return {names[name]: value for name, value in found.items()}

    def set_many(self, items: dict) -> None:
        named = {self._name(key): value for key, value in items.items()}
        if named:
            self._try(lambda: cache.set_many(named, self._seconds))

    def _name(self, key) -> str:
        # Hashed because keys hold user text and can be long.
        return f"{self._prefix}:{hashlib.sha256(repr(key).encode()).hexdigest()}"

    def _try(self, action: Callable):
        try:
            return action()
        except RedisError as error:
            logger.warning("Cache unavailable (%s); continuing without it", type(error).__name__)
            return None
