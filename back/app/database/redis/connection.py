"""Redis 连接管理（惰性连接 + 不可用降级）。"""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Any | None = None
_init_failed = False


def get_redis() -> Any | None:
    """返回 redis 客户端；不可用时返回 ``None``，由上层降级到内存实现。"""
    global _client, _init_failed
    if _client is not None:
        return _client
    if _init_failed:
        return None
    try:
        import redis

        client = redis.Redis.from_url(
            settings.effective_redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=2,
        )
        client.ping()
        _client = client
        logger.info("Redis 连接成功: %s", settings.effective_redis_url)
    except Exception as exc:  # pragma: no cover - 依赖环境
        _init_failed = True
        logger.warning("Redis 不可用，短期记忆将降级为进程内存储: %s", exc)
    return _client


def redis_health() -> tuple[bool, str]:
    client = get_redis()
    if client is None:
        return False, "redis unavailable"
    try:
        client.ping()
        return True, "ok"
    except Exception as exc:  # pragma: no cover
        return False, str(exc)


def close_redis() -> None:
    global _client, _init_failed
    if _client is not None:
        try:
            _client.close()
        except Exception:  # pragma: no cover
            pass
    _client = None
    _init_failed = False
