import threading

from quantify.app.plotmon.caching.base_cache import BaseCache


class InMemoryCache(BaseCache):
    """
    Thread-safe in memory cache implementation.
    """

    def __init__(self):
        # Double-checked locking to avoid race condition in __init__
        if not hasattr(self, "_cache"):
            self._cache = {}
            self._cache_lock = threading.Lock()

    def set(self, cache_id: str, data: dict):
        with self._cache_lock:
            self._cache[cache_id] = data

    def get(self, cache_id: str) -> dict | None:
        with self._cache_lock:
            return self._cache.get(cache_id, None)

    def get_all(self, prefix: str = "", suffix: str = "") -> dict[str, dict]:
        with self._cache_lock:
            return {
                key: value
                for key, value in self._cache.items()
                if key.startswith(prefix) and key.endswith(suffix)
            }
    def clear(self) -> None:
        """
        Clear all data from the cache.
        """
        with self._cache_lock:
            self._cache.clear()
