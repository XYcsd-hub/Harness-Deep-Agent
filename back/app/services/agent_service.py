"""Agent 配置与运行管理服务。

职责：AgentConfig 的 CRUD、调用 SupervisorAgent 执行任务并落 Task 表、
聚合生命周期与运行时状态。Harness/Runtime 组件延迟导入，缺失时降级。
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.constants import TaskStatus
from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.database.postgres.connection import session_scope
from app.database.postgres.models import AgentConfig, Task
from app.schemas.agent import AgentConfigCreate, AgentConfigOut, AgentConfigUpdate, AgentRunRequest
from app.services import task_service

os.environ.setdefault("PGCONNECT_TIMEOUT", "2")

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _make_task_no() -> str:
    return f"TASK{_utcnow():%Y%m%d%H%M%S}{uuid.uuid4().hex[:8].upper()}"


def _resolve(module_paths: tuple[str, ...], attr: str) -> Any:
    for module_path in module_paths:
        try:
            module = __import__(module_path, fromlist=[attr])
        except Exception:
            continue
        target = getattr(module, attr, None)
        if target is not None:
            return target
    return None


def _load_supervisor() -> Any:
    try:
        from app.agents.supervisor.supervisor_agent import get_supervisor_agent

        return get_supervisor_agent()
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("SupervisorAgent 尚不可用: %s", exc)
        return None


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
def list_agents(
    db: Any,
    *,
    page: int = 1,
    page_size: int = 10,
    agent_type: str | None = None,
    is_enabled: bool | None = None,
) -> tuple[list[AgentConfigOut], int]:
    try:
        conditions = []
        if agent_type:
            conditions.append(AgentConfig.agent_type == agent_type)
        if is_enabled is not None:
            conditions.append(AgentConfig.is_enabled.is_(bool(is_enabled)))
        stmt = select(AgentConfig)
        count_stmt = select(func.count()).select_from(AgentConfig)
        for condition in conditions:
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        total = db.execute(count_stmt).scalar_one()
        stmt = (
            stmt.order_by(AgentConfig.id.desc())
            .offset((max(page, 1) - 1) * page_size)
            .limit(page_size)
        )
        rows = db.execute(stmt).scalars().all()
        return [AgentConfigOut.model_validate(row) for row in rows], int(total)
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询 Agent 列表失败: %s", exc)
        return [], 0


def get_agent(db: Any, agent_id: int) -> AgentConfigOut:
    try:
        agent = db.get(AgentConfig, agent_id)
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询 Agent 失败: %s", exc)
        raise ServiceUnavailableError("数据库不可用，无法读取 Agent 配置") from exc
    if agent is None:
        raise NotFoundError(f"Agent 不存在: {agent_id}")
    return AgentConfigOut.model_validate(agent)


def create_agent(db: Any, payload: AgentConfigCreate) -> AgentConfigOut:
    try:
        agent = AgentConfig(**payload.model_dump())
        db.add(agent)
        db.commit()
        db.refresh(agent)
        return AgentConfigOut.model_validate(agent)
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Agent 名称已存在") from exc
    except Exception as exc:  # pragma: no cover - 依赖环境
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("创建 Agent 失败: %s", exc)
        raise ServiceUnavailableError("数据库不可用，无法创建 Agent 配置") from exc


def update_agent(db: Any, agent_id: int, payload: AgentConfigUpdate) -> AgentConfigOut:
    try:
        agent = db.get(AgentConfig, agent_id)
        if agent is None:
            raise NotFoundError(f"Agent 不存在: {agent_id}")
        for key, value in payload.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(agent, key, value)
        db.commit()
        db.refresh(agent)
        return AgentConfigOut.model_validate(agent)
    except NotFoundError:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Agent 名称已存在") from exc
    except Exception as exc:  # pragma: no cover - 依赖环境
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("更新 Agent 失败: %s", exc)
        raise ServiceUnavailableError("数据库不可用，无法更新 Agent 配置") from exc


def delete_agent(db: Any, agent_id: int) -> dict[str, Any]:
    try:
        agent = db.get(AgentConfig, agent_id)
        if agent is None:
            raise NotFoundError(f"Agent 不存在: {agent_id}")
        db.delete(agent)
        db.commit()
        return {"id": agent_id, "deleted": True}
    except NotFoundError:
        raise
    except Exception as exc:  # pragma: no cover - 依赖环境
        try:
            db.rollback()
        except Exception:
            pass
        logger.warning("删除 Agent 失败: %s", exc)
        raise ServiceUnavailableError("数据库不可用，无法删除 Agent 配置") from exc


# ---------------------------------------------------------------------------
# 运行
# ---------------------------------------------------------------------------
def _create_run_task(
    db: Any,
    agent: AgentConfigOut,
    payload: AgentRunRequest,
    task_no: str,
    session_id: str,
) -> int | None:
    data = {
        "task_no": task_no,
        "agent_id": agent.id,
        "conversation_id": payload.conversation_id,
        "task_type": "agent_run",
        "title": f"Agent 运行: {agent.name}",
        "input": {
            "message": payload.message,
            "session_id": session_id,
            "customer_id": payload.customer_id,
            "agent_name": agent.name,
        },
        "status": TaskStatus.RUNNING,
        "result": {},
        "error": None,
        "progress": 10,
        "started_at": _utcnow(),
        "finished_at": None,
    }
    try:
        row = Task(**data)
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("创建 Agent 运行任务失败（继续执行）: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return None


def _finish_run_task(
    task_id: int | None,
    status: str,
    result: dict[str, Any] | None,
    error: str | None = None,
) -> None:
    if task_id is None:
        return
    try:
        with session_scope() as session:
            task = session.get(Task, task_id)
            if task is None:
                return
            task.status = status
            if result is not None:
                task.result = result
            if error:
                task.error = error
            task.finished_at = _utcnow()
            task.progress = 100 if status == TaskStatus.SUCCEEDED else task.progress
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("更新 Agent 任务状态失败（已忽略）: %s", exc)


async def run_agent(
    db: Any, agent_id: int, payload: AgentRunRequest, user: Any = None
) -> dict[str, Any]:
    """运行 Agent：调用 SupervisorAgent，任务落 Task 表。"""
    agent = get_agent(db, agent_id)
    task_no = _make_task_no()
    session_id = payload.session_id or f"agent:{agent.id}:{uuid.uuid4().hex[:12]}"
    task_id = _create_run_task(db, agent, payload, task_no, session_id)
    started = time.perf_counter()

    try:
        supervisor = _load_supervisor()
        if supervisor is None:
            raise RuntimeError("SupervisorAgent 尚未就绪")
        result = await supervisor.run(
            payload.message,
            session_id=session_id,
            customer_id=payload.customer_id,
            task_no=task_no,
        )
        if not isinstance(result, dict):
            result = {"answer": str(result), "session_id": session_id}
        _finish_run_task(task_id, TaskStatus.SUCCEEDED, result)
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("Agent 运行失败: %s", exc)
        result = {
            "answer": "抱歉，Agent 核心暂不可用，请稍后再试。",
            "intent": "system_error",
            "plan": [],
            "tool_calls": [],
            "session_id": session_id,
            "task_no": task_no,
            "degraded": True,
            "error": f"{type(exc).__name__}: {exc}",
        }
        _finish_run_task(task_id, TaskStatus.FAILED, result, str(exc))

    result.setdefault("session_id", session_id)
    result.setdefault("task_no", task_no)
    result.setdefault("elapsed_ms", round((time.perf_counter() - started) * 1000, 2))
    return {
        "agent_id": agent.id,
        "agent_name": agent.name,
        "task_no": task_no,
        "task_id": task_id,
        "result": result,
    }


# ---------------------------------------------------------------------------
# 状态与任务
# ---------------------------------------------------------------------------
def agent_status(db: Any, agent_id: int) -> dict[str, Any]:
    agent = get_agent(db, agent_id)

    lifecycle: dict[str, Any] | None = None
    manager = _resolve(
        ("app.harness.lifecycle", "app.harness.lifecycle.lifecycle_manager"),
        "lifecycle_manager",
    )
    if manager is not None:
        for key in (str(agent.id), agent.name, f"agent:{agent.id}"):
            try:
                record = manager.get(key)
            except Exception as exc:  # pragma: no cover - 依赖环境
                logger.warning("读取生命周期状态失败: %s", exc)
                break
            if record:
                lifecycle = record
                break

    runtime: dict[str, Any] = {}
    runtime_manager = _resolve(
        ("app.harness.runtime", "app.harness.runtime.runtime"), "agent_runtime"
    )
    if runtime_manager is not None:
        try:
            if hasattr(runtime_manager, "status"):
                runtime["status"] = runtime_manager.status()
            if hasattr(runtime_manager, "snapshot"):
                runtime["snapshot"] = runtime_manager.snapshot()
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("读取运行时状态失败: %s", exc)
            runtime["error"] = f"{type(exc).__name__}: {exc}"

    state: dict[str, Any] | None = None
    state_manager = _resolve(
        ("app.harness.state_manager", "app.harness.state_manager.state_manager"),
        "state_manager",
    )
    if state_manager is not None:
        try:
            state = state_manager.get(str(agent.id))
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("读取 Agent 状态失败: %s", exc)

    return {
        "agent_id": agent.id,
        "name": agent.name,
        "enabled": agent.is_enabled,
        "lifecycle": lifecycle,
        "runtime": runtime,
        "state": state,
    }


def agent_tasks(
    db: Any, agent_id: int, *, page: int = 1, page_size: int = 10
) -> tuple[list[Any], int]:
    get_agent(db, agent_id)
    return task_service.list_tasks(
        db, page=page, page_size=page_size, agent_id=agent_id
    )


__all__ = [
    "list_agents",
    "get_agent",
    "create_agent",
    "update_agent",
    "delete_agent",
    "run_agent",
    "agent_status",
    "agent_tasks",
]
