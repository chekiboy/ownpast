import time
from collections.abc import Callable

CACHE_SECONDS = 3600


class PageCache(dict[str, tuple[float, str]]):
    """Each page built at most once an hour per key; a new memory shows within the hour."""

    def cached(self, key: str, build: Callable[[], str]) -> str:
        hit = self.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
        html = build()
        self[key] = (time.monotonic(), html)
        return html
