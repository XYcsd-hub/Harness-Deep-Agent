"""PostgreSQL 连接管理。

引擎按需惰性创建，这样即使本地尚未启动 PostgreSQL，应用依然可以启动、
健康检查接口也能返回依赖状态（便于脚手架阶段开发联调）。
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.postgres.base import Base

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        url = settings.sqlalchemy_url
        kwargs: dict = {"echo": settings.db_echo, "future": True, "pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in url:
                from sqlalchemy.pool import StaticPool

                kwargs["poolclass"] = StaticPool
        else:
            kwargs.update(
                pool_size=settings.db_pool_size, max_overflow=settings.db_pool_size
            )
            # 避免数据库不可达时健康检查/请求长时间阻塞
            kwargs["connect_args"] = {"connect_timeout": settings.db_connect_timeout}
        logger.info("创建数据库引擎: %s", _mask(url))
        _engine = create_engine(url, **kwargs)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False
        )
    return _session_factory


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """脚本/后台任务使用的会话上下文。"""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(create_all: bool = True) -> bool:
    """初始化数据库结构。返回是否成功（失败不抛出，便于无库启动）。"""
    # 确保所有模型已注册到 Base.metadata
    import app.database.postgres.models  # noqa: F401

    try:
        if create_all:
            Base.metadata.create_all(bind=get_engine())
        logger.info("数据库结构初始化完成")
        return True
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("数据库初始化失败（服务仍可启动）: %s", exc)
        return False


def check_database() -> tuple[bool, str]:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:  # pragma: no cover - 依赖环境
        return False, str(exc)


def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def _mask(url: str) -> str:
    if "@" not in url:
        return url
    head, tail = url.split("@", 1)
    if "://" in head and ":" in head.split("://", 1)[1]:
        scheme, creds = head.split("://", 1)
        user = creds.split(":", 1)[0]
        return f"{scheme}://{user}:***@{tail}"
    return url
