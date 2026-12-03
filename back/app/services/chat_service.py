"""智能客服对话服务。

职责：会话/消息的持久化（数据库不可用时降级到进程内存储）、调用
``SupervisorAgent`` 完成一次性对话与流式对话，并负责 SSE 事件源的产出。
底层 Agent/Harness 组件按需延迟导入，缺失时不影响本模块导入。
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from itertools import count
from typing import Any, AsyncIterator

from sqlalchemy import func, select, text

from app.core.exceptions import NotFoundError
from app.database.postgres.connection import session_scope
from app.database.postgres.models import Conversation, Message
from app.schemas.chat import ChatRequest, ConversationCreate, ConversationOut, MessageOut

# 数据库不可达时让 psycopg 快速失败（默认会一直等待），保证降级路径可控。
os.environ.setdefault("PGCONNECT_TIMEOUT", "2")

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 内存降级存储（无数据库时使用，保证对话功能可用）
# ---------------------------------------------------------------------------
_memory_lock = threading.Lock()
_memory_conversations: dict[int, dict[str, Any]] = {}
_memory_messages: dict[int, list[dict[str, Any]]] = {}
_memory_conversation_seq = count(1)
_memory_message_seq = count(1)

# 数据库可用性探测缓存，避免每次请求都等待连接超时
_DB_CHECK_TTL = 15.0
_db_state: bool | None = None
_db_checked_at = 0.0


def database_ready(force: bool = False) -> bool:
    """探测数据库是否可用（带 TTL 缓存），不可用时调用方应走降级逻辑。"""
    global _db_state, _db_checked_at
    now = time.monotonic()
    if not force and _db_state is not None and (now - _db_checked_at) < _DB_CHECK_TTL:
        return _db_state
    _db_checked_at = now
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
        _db_state = True
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("数据库不可用，对话数据降级到内存存储: %s", exc)
        _db_state = False
    return _db_state


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso_now() -> str:
    return _utcnow().isoformat()


def _make_conversation_no() -> str:
    return f"CONV{_utcnow():%Y%m%d%H%M%S}{uuid.uuid4().hex[:8].upper()}"


def _load_supervisor() -> Any:
    """延迟导入 SupervisorAgent，避免并行开发期导入失败。"""
    try:
        from app.agents.supervisor.supervisor_agent import get_supervisor_agent

        return get_supervisor_agent()
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("SupervisorAgent 尚不可用: %s", exc)
        return None


def _load_event_manager() -> Any:
    try:
        from app.harness.event_manager import event_manager

        return event_manager
    except Exception:
        try:
            from app.harness.event_manager.event_manager import event_manager

            return event_manager
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.debug("event_manager 尚不可用: %s", exc)
            return None


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------
def resolve_session(request: ChatRequest) -> tuple[str, int | None]:
    """解析会话标识：优先 ``conversation_id``（session_id = ``conv:{id}``）。"""
    if request.conversation_id is not None:
        return f"conv:{request.conversation_id}", request.conversation_id
    if request.session_id:
        return request.session_id, None
    return f"session-{uuid.uuid4().hex[:12]}", None


def create_conversation(db: Any, payload: ConversationCreate, user: Any = None) -> ConversationOut:
    """创建会话：优先写数据库，失败时返回内存会话。"""
    data = {
        "conversation_no": _make_conversation_no(),
        "customer_id": payload.customer_id,
        "user_id": payload.user_id or getattr(user, "id", None),
        "channel": payload.channel or "web",
        "title": payload.title,
        "status": "active",
        "extra": payload.extra or {},
        "last_message_at": None,
    }

    if database_ready():
        try:
            conversation = Conversation(**data)
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
            return ConversationOut.model_validate(conversation)
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("创建会话写库失败，使用内存会话: %s", exc)
            try:
                db.rollback()
            except Exception:
                pass

    now = _utcnow()
    with _memory_lock:
        conversation_id = next(_memory_conversation_seq)
        item = {
            "id": conversation_id,
            **data,
            "summary": None,
            "created_at": now,
            "updated_at": now,
        }
        _memory_conversations[conversation_id] = item
        _memory_messages.setdefault(conversation_id, [])
    logger.info("创建内存会话成功: %s", data["conversation_no"])
    return ConversationOut.model_validate(item)


def list_conversations(
    db: Any,
    page: int = 1,
    page_size: int = 10,
    *,
    status: str | None = None,
    customer_id: int | None = None,
) -> tuple[list[ConversationOut], int]:
    """分页查询会话列表（数据库不可用时读取内存会话）。"""
    if database_ready():
        try:
            conditions = []
            if status:
                conditions.append(Conversation.status == status)
            if customer_id is not None:
                conditions.append(Conversation.customer_id == customer_id)
            stmt = select(Conversation)
            count_stmt = select(func.count()).select_from(Conversation)
            for condition in conditions:
                stmt = stmt.where(condition)
                count_stmt = count_stmt.where(condition)
            total = db.execute(count_stmt).scalar_one()
            stmt = (
                stmt.order_by(Conversation.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            rows = db.execute(stmt).scalars().all()
            return [ConversationOut.model_validate(row) for row in rows], int(total)
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("查询会话列表失败，使用内存数据: %s", exc)

    with _memory_lock:
        items = list(_memory_conversations.values())
    if status:
        items = [item for item in items if item.get("status") == status]
    if customer_id is not None:
        items = [item for item in items if item.get("customer_id") == customer_id]
    items.sort(key=lambda item: item.get("id", 0), reverse=True)
    total = len(items)
    start = (page - 1) * page_size
    page_items = [ConversationOut.model_validate(item) for item in items[start : start + page_size]]
    return page_items, total


def get_conversation(db: Any, conversation_id: int) -> ConversationOut:
    """按主键获取会话，不存在时抛 ``NotFoundError``。"""
    if database_ready():
        try:
            conversation = db.get(Conversation, conversation_id)
            if conversation is not None:
                return ConversationOut.model_validate(conversation)
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("查询会话详情失败，使用内存数据: %s", exc)

    with _memory_lock:
        item = _memory_conversations.get(conversation_id)
    if item is None:
        raise NotFoundError(f"会话不存在: {conversation_id}")
    return ConversationOut.model_validate(item)


def list_messages(db: Any, conversation_id: int, limit: int = 200) -> list[MessageOut]:
    """查询会话消息（按时间正序）。"""
    if database_ready():
        try:
            stmt = (
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.id.asc())
                .limit(max(limit, 1))
            )
            rows = db.execute(stmt).scalars().all()
            if rows:
                return [MessageOut.model_validate(row) for row in rows]
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("查询会话消息失败，使用内存数据: %s", exc)

    with _memory_lock:
        items = list(_memory_messages.get(conversation_id, []))
    return [MessageOut.model_validate(item) for item in items[: max(limit, 1)]]


def close_conversation(db: Any, conversation_id: int) -> dict[str, Any]:
    """关闭会话。"""
    if database_ready():
        try:
            conversation = db.get(Conversation, conversation_id)
            if conversation is not None:
                conversation.status = "closed"
                db.commit()
                return {
                    "id": conversation.id,
                    "conversation_no": conversation.conversation_no,
                    "status": conversation.status,
                }
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("关闭会话写库失败，尝试内存数据: %s", exc)
            try:
                db.rollback()
            except Exception:
                pass

    with _memory_lock:
        item = _memory_conversations.get(conversation_id)
        if item is not None:
            item["status"] = "closed"
            item["updated_at"] = _utcnow()
            return {
                "id": item["id"],
                "conversation_no": item["conversation_no"],
                "status": item["status"],
            }
    raise NotFoundError(f"会话不存在: {conversation_id}")


# ---------------------------------------------------------------------------
# 消息落库（失败忽略）
# ---------------------------------------------------------------------------
def persist_message(
    conversation_id: int | None,
    role: str,
    content: str | None,
    *,
    meta: dict[str, Any] | None = None,
    tool_calls: list[Any] | None = None,
) -> None:
    """把消息写入数据库或内存存储；任何失败都只记录日志。"""
    if conversation_id is None:
        return

    if database_ready():
        try:
            with session_scope() as session:
                conversation = session.get(Conversation, conversation_id)
                if conversation is None:
                    return
                session.add(
                    Message(
                        conversation_id=conversation_id,
                        role=role,
                        content=content,
                        meta=meta or {},
                        tool_calls=tool_calls or [],
                    )
                )
                conversation.last_message_at = _utcnow()
            return
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("消息落库失败（已忽略）: %s", exc)
            return

    with _memory_lock:
        if conversation_id not in _memory_conversations:
            return
        message_id = next(_memory_message_seq)
        item = {
            "id": message_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "tool_calls": tool_calls or [],
            "tool_call_id": None,
            "meta": meta or {},
            "tokens": 0,
            "created_at": _utcnow(),
        }
        _memory_messages.setdefault(conversation_id, []).append(item)
        _memory_conversations[conversation_id]["last_message_at"] = item["created_at"]


# ---------------------------------------------------------------------------
# 对话补全 / 流式对话
# ---------------------------------------------------------------------------
def _fallback_result(session_id: str, elapsed_ms: float, error: str) -> dict[str, Any]:
    return {
        "answer": "抱歉，智能客服核心（SupervisorAgent）暂不可用，请稍后再试。",
        "intent": "system_error",
        "plan": [],
        "tool_calls": [],
        "session_id": session_id,
        "task_no": None,
        "elapsed_ms": round(elapsed_ms, 2),
        "degraded": True,
        "error": error,
    }


async def complete(db: Any, request: ChatRequest, user: Any = None) -> dict[str, Any]:
    """执行一次完整对话（非流式），并尽力把消息落库。"""
    session_id, conversation_id = resolve_session(request)
    started = time.perf_counter()

    persist_message(conversation_id, "user", request.message, meta={"source": "api"})

    try:
        supervisor = _load_supervisor()
        if supervisor is None:
            raise RuntimeError("SupervisorAgent 尚未就绪")
        result = await supervisor.run(
            request.message,
            session_id=session_id,
            customer_id=request.customer_id,
            task_no=None,
        )
        if not isinstance(result, dict):
            result = {"answer": str(result), "session_id": session_id}
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("对话执行失败，返回降级回复: %s", exc)
        result = _fallback_result(
            session_id, (time.perf_counter() - started) * 1000, f"{type(exc).__name__}: {exc}"
        )

    result.setdefault("session_id", session_id)
    result.setdefault("elapsed_ms", round((time.perf_counter() - started) * 1000, 2))

    persist_message(
        conversation_id,
        "assistant",
        result.get("answer"),
        meta={
            "intent": result.get("intent"),
            "plan": result.get("plan"),
            "degraded": result.get("degraded", False),
        },
        tool_calls=result.get("tool_calls") or [],
    )

    event_manager = _load_event_manager()
    if event_manager is not None:
        try:
            event_manager.publish(
                "message.created",
                {
                    "session_id": session_id,
                    "conversation_id": conversation_id,
                    "intent": result.get("intent"),
                    "answer_length": len(str(result.get("answer") or "")),
                },
                source="chat_service",
                session_id=session_id,
            )
        except Exception:
            pass
    return result


def _normalize_stream_event(raw: Any) -> dict[str, Any]:
    """把 Supervisor 产出的任意事件规范化为 SSE 事件字典。"""
    if not isinstance(raw, dict):
        return {"type": "message", "data": {"content": str(raw)}, "timestamp": _iso_now()}
    event = dict(raw)
    if not event.get("type"):
        event["type"] = "message"
    if not isinstance(event.get("data"), dict):
        event["data"] = {"content": event.get("data")}
    event.setdefault("timestamp", _iso_now())
    return event


async def stream_events(request: ChatRequest) -> AsyncIterator[dict[str, Any]]:
    """产出 Supervisor 的流式事件；异常时产出 error 事件后结束。"""
    session_id, conversation_id = resolve_session(request)
    persist_message(conversation_id, "user", request.message, meta={"source": "stream"})

    answer_parts: list[str] = []
    done_answer: str | None = None
    done_seen = False
    failed = False

    try:
        supervisor = _load_supervisor()
        if supervisor is None:
            raise RuntimeError("SupervisorAgent 尚未就绪")
        async for raw in supervisor.stream(
            request.message,
            session_id=session_id,
            customer_id=request.customer_id,
            task_no=None,
        ):
            event = _normalize_stream_event(raw)
            event_type = event.get("type")
            data = event.get("data") or {}
            if event_type == "message":
                answer_parts.append(str(data.get("content") or ""))
            elif event_type == "done":
                done_seen = True
                done_answer = str(data.get("answer") or "")
            elif event_type == "error":
                failed = True
            yield event
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("流式对话失败: %s", exc)
        failed = True
        yield {
            "type": "error",
            "data": {"message": f"对话处理失败: {exc}", "session_id": session_id},
            "timestamp": _iso_now(),
        }

    if not done_seen and not failed:
        yield {
            "type": "done",
            "data": {"answer": "".join(answer_parts), "session_id": session_id},
            "timestamp": _iso_now(),
        }

    final_answer = done_answer or "".join(answer_parts)
    if final_answer:
        persist_message(
            conversation_id,
            "assistant",
            final_answer,
            meta={"degraded": failed, "session_id": session_id},
        )


__all__ = [
    "database_ready",
    "resolve_session",
    "create_conversation",
    "list_conversations",
    "get_conversation",
    "list_messages",
    "close_conversation",
    "persist_message",
    "complete",
    "stream_events",
]
