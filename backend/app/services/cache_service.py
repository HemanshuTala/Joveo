from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)


class CacheService:
    """Cache service supporting Redis when configured and an in-memory TTL fallback."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._memory_store: dict[str, tuple[float, str]] = {}
        self._redis = None
        self.backend_name = "memory"

        if self._settings.redis_url:
            try:
                import redis

                client = redis.from_url(self._settings.redis_url, decode_responses=True)
                client.ping()
                self._redis = client
                self.backend_name = "redis"
            except Exception as exc:
                logger.warning("Redis unavailable (%s); falling back to in-memory cache.", exc)
                self._redis = None
                self.backend_name = "memory"

    @staticmethod
    def make_key(prefix: str, payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, default=str)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
        return f"tms:{prefix}:{digest}"

    def get(self, key: str) -> Optional[Any]:
        if self._redis is not None:
            try:
                val = self._redis.get(key)
                return json.loads(val) if val else None
            except Exception as exc:
                logger.warning("Redis get failed: %s", exc)

        entry = self._memory_store.get(key)
        if not entry:
            return None
        expires_at, raw = entry
        if time.time() > expires_at:
            self._memory_store.pop(key, None)
            return None
        return json.loads(raw)

    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = ttl_seconds or self._settings.cache_ttl_seconds
        serialized = json.dumps(value, default=str)
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl, serialized)
                return
            except Exception as exc:
                logger.warning("Redis set failed: %s", exc)
        self._memory_store[key] = (time.time() + ttl, serialized)


_cache_instance: Optional[CacheService] = None


def get_cache_service() -> CacheService:
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = CacheService()
    return _cache_instance
