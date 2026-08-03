from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after: int


class RateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.RLock()
        self._redis = None
        self._checked = False

    def _client(self):
        if self._checked:
            return self._redis
        self._checked = True
        try:
            from redis import Redis

            self._redis = Redis.from_url(
                get_settings().redis_url,
                decode_responses=True,
                socket_connect_timeout=0.25,
                socket_timeout=0.4,
            )
            self._redis.ping()
        except Exception:
            self._redis = None
        return self._redis

    def check(self, key: str, limit: int, window_seconds: int = 60) -> RateLimitResult:
        client = self._client()
        if client is not None:
            bucket = int(time.time() // window_seconds)
            redis_key = f"bayan:rl:{bucket}:{key}"
            try:
                count = int(client.incr(redis_key))
                if count == 1:
                    client.expire(redis_key, window_seconds + 2)
                retry = window_seconds - int(time.time() % window_seconds)
                return RateLimitResult(count <= limit, max(limit - count, 0), retry)
            except Exception:
                self._redis = None
                logger.warning("Redis rate-limit operation failed; using the local limiter")

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                retry = max(1, int(window_seconds - (now - events[0])))
                return RateLimitResult(False, 0, retry)
            events.append(now)
            return RateLimitResult(True, limit - len(events), window_seconds)


rate_limiter = RateLimiter()
