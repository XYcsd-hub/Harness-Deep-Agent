"""记忆接口：查询数据库记忆、写入/召回长期记忆、删除记忆记录。"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.response import ok
from app.dependencies import OptionalUser
from app.schemas.memory import MemoryOut, RecallRequest, RememberRequest

os.environ.setdefault("PGCONNECT_TIMEOUT", "2")

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/memory", tags=["记忆管理"])


def _optional_db() -> Generator[Session | None, None, None]:
    """可选的数据库会话：引擎/驱动不可用时返回 ``None``，接口返回空/降级数据。"""
    session: Session | None = None
    try:
        from app.database.postgres.connection import get_session_factory

        session = get_session_factory()()
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("数据库会话不可用，记忆查询降级: %s", exc)
    try:
        yield session
    finally:
        if session is not None:
            try:
                session.close()
            except Exception:
                pass


OptionalDb = Annotated[Session | None, Depends(_optional_db)]


def _memory_manager() -> Any:
    for module_path in ("app.harness.memory_manager", "app.harness.memory_manager.memory_manager"):
        try:
            module = __import__(module_path, fromlist=["memory_manager"])
            manager = getattr(module, "memory_manager", None)
            if manager is not None:
                return manager
        except Exception:
            continue
    return None


@router.get("/{owner_id}", summary="记忆列表")
def list_memory(
    owner_id: str,
    db: OptionalDb,
    user: OptionalUser,
    scope: str | None = Query(default=None, description="记忆范围"),
    limit: int = Query(default=50, ge=1, le=500, description="返回条数"),
) -> dict[str, Any]:
    from app.database.postgres.models import Memory

    try:
        stmt = select(Memory).where(Memory.owner_id == owner_id)
        if scope:
            stmt = stmt.where(Memory.scope == scope)
        stmt = stmt.order_by(Memory.id.desc()).limit(limit)
        rows = db.execute(stmt).scalars().all()
        return ok([MemoryOut.model_validate(row) for row in rows])
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询记忆列表失败，返回空数据: %s", exc)
        return ok([])


@router.post("/remember", summary="写入长期记忆")
def remember(payload: RememberRequest, user: OptionalUser) -> dict[str, Any]:
    manager = _memory_manager()
    if manager is None or not hasattr(manager, "remember"):
        return ok(
            {
                "success": False,
                "degraded": True,
                "error": "记忆管理器（memory_manager）尚未就绪",
            }
        )
    try:
        result = manager.remember(
            payload.owner_type,
            payload.owner_id,
            payload.content,
            scope=payload.scope,
            metadata=payload.metadata,
            importance=payload.importance,
        )
        return ok(result)
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("写入记忆失败: %s", exc)
        return ok(
            {
                "success": False,
                "degraded": True,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )


@router.post("/recall", summary="召回记忆")
def recall(payload: RecallRequest, user: OptionalUser) -> dict[str, Any]:
    manager = _memory_manager()
    if manager is None or not hasattr(manager, "recall"):
        return ok([])
    try:
        results = manager.recall(
            payload.query, owner_id=payload.owner_id, top_k=payload.top_k
        )
        return ok(list(results or []))
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("召回记忆失败，返回空数据: %s", exc)
        return ok([])


@router.delete("/{memory_id}", summary="删除记忆")
def delete_memory(memory_id: int, db: OptionalDb, user: OptionalUser) -> dict[str, Any]:
    from app.database.postgres.models import Memory

    try:
        memory = db.get(Memory, memory_id)
        if memory is None:
            raise NotFoundError(f"记忆不存在: {memory_id}")
        db.delete(memory)
        db.commit()
        return ok({"id": memory_id, "deleted": True})
    except NotFoundError:
        raise
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("删除记忆失败: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return ok(
            {
                "id": memory_id,
                "deleted": False,
                "degraded": True,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )


__all__ = ["router"]
