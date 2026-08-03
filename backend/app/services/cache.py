from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class CacheEntry:
    value: Any
    expires_at: float


class AnswerCache:
    """Redis-backed cache with a bounded, thread-safe local fallback."""

    def __init__(self) -> None:
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.RLock()
        self._redis = None
        self._redis_checked = False
        self.hits = 0
        self.misses = 0
        self._namespace = 1

    def _client(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        try:
            from redis import Redis

            self._redis = Redis.from_url(
                get_settings().redis_url,
                decode_responses=True,
                socket_connect_timeout=0.35,
                socket_timeout=0.5,
                health_check_interval=30,
            )
            self._redis.ping()
        except Exception:
            self._redis = None
        return self._redis

    def _version(self) -> int:
        client = self._client()
        if client is None:
            return self._namespace
        try:
            value = client.get("bayan:knowledge-version")
            if value is None:
                client.set("bayan:knowledge-version", "1", nx=True)
                return 1
            return int(value)
        except Exception:
            self._redis = None
            logger.warning("Redis cache version lookup failed; using the local namespace")
            return self._namespace

    def _key(self, key: str) -> str:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return f"bayan:answer:v{self._version()}:{digest}"

    def get(self, key: str) -> Any | None:
        full_key = self._key(key)
        client = self._client()
        if client is not None:
            try:
                payload = client.get(full_key)
                if payload is not None:
                    self.hits += 1
                    return json.loads(payload)
            except Exception:
                self._redis = None
                logger.warning("Redis cache read failed; using the bounded local fallback")
        now = time.time()
        with self._lock:
            entry = self._entries.get(full_key)
            if entry is None or entry.expires_at <= now:
                self._entries.pop(full_key, None)
                self.misses += 1
                return None
            self._entries.move_to_end(full_key)
            self.hits += 1
            return entry.value

    def set(self, key: str, value: Any) -> None:
        settings = get_settings()
        full_key = self._key(key)
        client = self._client()
        if client is not None:
            try:
                client.setex(full_key, settings.cache_ttl_seconds, json.dumps(value, ensure_ascii=False))
                return
            except Exception:
                self._redis = None
                logger.warning("Redis cache write failed; using the bounded local fallback")
        with self._lock:
            self._entries[full_key] = CacheEntry(value, time.time() + settings.cache_ttl_seconds)
            self._entries.move_to_end(full_key)
            while len(self._entries) > settings.cache_max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        client = self._client()
        if client is not None:
            try:
                client.incr("bayan:knowledge-version")
            except Exception:
                self._redis = None
                logger.warning("Redis cache version update failed; rotating the local namespace")
        with self._lock:
            self._namespace += 1
            self._entries.clear()

    def stats(self) -> dict[str, Any]:
        return {
            "backend": "redis" if self._client() is not None else "memory",
            "entries": len(self._entries),
            "hits": self.hits,
            "misses": self.misses,
            "knowledge_version": self._version(),
        }


answer_cache = AnswerCache()
