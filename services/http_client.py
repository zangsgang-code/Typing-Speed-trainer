"""A small base class for JSON APIs: timeout, error handling and a time-limited cache."""

import threading
import time

import requests

from .errors import ServiceUnavailableError


class CachedJsonClient:
    """Calls one external JSON API.

    - Every request has a timeout, so a slow API cannot freeze a page.
    - Network errors, timeouts, rate limits and bad JSON become ServiceUnavailableError.
    - Answers are cached for `ttl` seconds to stay inside free usage limits.
    Subclasses override parse() to keep only the fields TypeTrack needs.
    """

    name = "External API"
    user_agent = "TypeTrack/1.0 (typing trainer, school project)"

    def __init__(self, base_url, timeout=5.0, ttl=3600, clock=time.monotonic):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.ttl = ttl
        self._clock = clock
        self.__cache = {}
        self.__lock = threading.Lock()
        self.calls = 0

    def _cache_get(self, key):
        with self.__lock:
            entry = self.__cache.get(key)
            if entry is None:
                return None
            stored_at, value = entry
            if self._clock() - stored_at > self.ttl:
                del self.__cache[key]
                return None
            return value

    def _cache_set(self, key, value):
        with self.__lock:
            self.__cache[key] = (self._clock(), value)

    def clear_cache(self):
        with self.__lock:
            self.__cache.clear()

    def cached_keys(self):
        with self.__lock:
            return list(self.__cache)

    def parse(self, data):
        return data

    def handle_status(self, response, path):
        if response.status_code == 429:
            raise ServiceUnavailableError(f"{self.name} is busy right now (rate limit). Try again in a minute.")
        response.raise_for_status()

    def get_json(self, path, params=None):
        key = (path, tuple(sorted((params or {}).items())))
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        url = f"{self.base_url}{path}"
        try:
            self.calls += 1
            response = requests.get(
                url, params=params, timeout=self.timeout, headers={"User-Agent": self.user_agent}
            )
            self.handle_status(response, path)
            data = response.json()
        except requests.Timeout as exc:
            raise ServiceUnavailableError(f"{self.name} took too long to answer. Please try again.") from exc
        except requests.RequestException as exc:
            raise ServiceUnavailableError(f"{self.name} is not reachable right now. Please try again later.") from exc
        except ValueError as exc:
            raise ServiceUnavailableError(f"{self.name} sent an answer we could not read.") from exc
        result = self.parse(data)
        self._cache_set(key, result)
        return result
