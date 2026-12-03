"""缓存读写：优先 Redis，不可用时使用带 TTL 的进程内缓存。"""

from __future__ import annotations

import json
import time
from typing import Any

from app.database.redis.connection import get_redis

_memory_cache: dict[str, tuple[float | None, str]] = {}


class CacheRepository:
    def __init__(self, prefix: str = "cs:cache:") -> None:
        self.prefix = prefix

    def _key(self, key: str) -> str:
        return f"{self.prefix}{key}"

    def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        payload = json.dumps(value, ensure_ascii=False, default=str)
        client = get_redis()
        if client is not None:
            try:
                client.set(self._key(key), payload, ex=ttl)
                return
            except Exception:  # pragma: no cover
                pass
        expire_at = time.time() + ttl if ttl else None
        _memory_cache[self._key(key)] = (expire_at, payload)

    def get_json(self, key: str, default: Any = None) -> Any:
        client = get_redis()
        if client is not None:
            try:
                payload = client.get(self._key(key))
                if payload is not None:
                    return json.loads(payload)
            except Exception:  # pragma: no cover
                pass
        item = _memory_cache.get(self._key(key))
        if item is None:
            return default
        expire_at, payload = item
        if expire_at is not None and expire_at < time.time():
            _memory_cache.pop(self._key(key), None)
            return default
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return default

    def delete(self, key: str) -> None:
        client = get_redis()
        if client is not None:
            try:
                client.delete(self._key(key))
            except Exception:  # pragma: no cover
                pass
        _memory_cache.pop(self._key(key), None)

    def push_list(self, key: str, value: Any, max_len: int = 20, ttl: int | None = None) -> None:
        items = self.get_json(key, []) or []
        items.append(value)
        self.set_json(key, items[-max_len:], ttl=ttl)

    def get_list(self, key: str) -> list[Any]:
        return self.get_json(key, []) or []


cache_repository = CacheRepository()
