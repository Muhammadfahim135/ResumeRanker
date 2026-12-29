"""In-memory sliding-window rate limiting.

Counters live in the process. When running more than one API process, put a shared limiter
(for example at the reverse proxy) in front; see docs/05-deployment.md.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import RateLimited


class SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def hit(self, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        with self._lock:
            if now - self._last_sweep > 300:
                self._sweep(now)
            hits = self._hits[key]
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def full(self, key: str, limit: int, window: float) -> bool:
        """Whether `hit` would refuse, without counting."""
        with self._lock:
            hits = self._hits.get(key, ())
            return sum(moment > time.monotonic() - window for moment in hits) >= limit

    def _sweep(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or v[-1] < now - 3600]:
            del self._hits[key]
        self._last_sweep = now

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


window = SlidingWindow()


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int, seconds: int = 60):
    """Dependency factory: at most `limit` calls per client within `seconds`."""

    def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        if not window.hit(f"{name}:{client_ip(request)}", limit, seconds):
            raise RateLimited("Too many requests. Please wait a moment and try again.")

    return dependency
