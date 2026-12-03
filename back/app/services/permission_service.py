"""权限与审批服务。

职责：角色权限读取/更新（委托 ``permission_manager``）、审批单查询与
同意/拒绝（委托 ``approval_manager``），并在审批后同步关联任务状态。
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.core.constants import Roles, TaskStatus
from app.core.exceptions import BusinessError, NotFoundError, ServiceUnavailableError
from app.database.postgres.models import Task
from app.schemas.permission import RolePermissionsUpdate

os.environ.setdefault("PGCONNECT_TIMEOUT", "2")

logger = logging.getLogger(__name__)

_ROLE_NAMES = {
    Roles.ADMIN: "管理员",
    Roles.AGENT: "客服",
    Roles.CUSTOMER: "客户",
}
_ROLE_DESCRIPTIONS = {
    Roles.ADMIN: "系统全部权限，可管理 Agent、知识库、权限与审批",
    Roles.AGENT: "客服坐席，可处理客户、订单、工单与对话",
    Roles.CUSTOMER: "客户，可查询自身订单、物流与发起对话",
}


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


def _permission_manager() -> Any:
    return _resolve(
        ("app.harness.permission_manager", "app.harness.permission_manager.permission_manager"),
        "permission_manager",
    )


def _approval_manager() -> Any:
    return _resolve(
        ("app.harness.permission_manager", "app.harness.permission_manager.approval_manager"),
        "approval_manager",
    )


def _default_policies() -> dict[str, list[str]]:
    policies = _resolve(
        ("app.harness.permission_manager.access_policy", "app.harness.permission_manager"),
        "DEFAULT_ROLE_POLICIES",
    )
    return dict(policies) if isinstance(policies, dict) else {}


# ---------------------------------------------------------------------------
# 角色与权限
# ---------------------------------------------------------------------------
def list_roles() -> list[dict[str, Any]]:
    policies = _default_policies()
    roles: list[dict[str, Any]] = []
    for role in Roles.ALL:
        roles.append(
            {
                "role": role,
                "display_name": _ROLE_NAMES.get(role, role),
                "description": _ROLE_DESCRIPTIONS.get(role, ""),
                "permissions": policies.get(role, []),
            }
        )
    # 额外注册在策略中的自定义角色
    for role, permissions in policies.items():
        if role not in Roles.ALL:
            roles.append(
                {
                    "role": role,
                    "display_name": role,
                    "description": "自定义角色",
                    "permissions": permissions,
                }
            )
    return roles


def get_role_permissions(role: str) -> dict[str, Any]:
    policies = _default_policies()
    if role not in Roles.ALL and role not in policies:
        raise NotFoundError(f"角色不存在: {role}")

    manager = _permission_manager()
    if manager is not None and hasattr(manager, "get_role_permissions"):
        try:
            data = manager.get_role_permissions(role)
            if isinstance(data, dict):
                return data
            return {"role": role, "permissions": data}
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("读取角色权限失败，使用默认策略: %s", exc)

    return {
        "role": role,
        "permissions": policies.get(role, []),
        "degraded": True,
    }


def update_role_permissions(
    role: str, payload: RolePermissionsUpdate
) -> dict[str, Any]:
    policies = _default_policies()
    if role not in Roles.ALL and role not in policies:
        raise NotFoundError(f"角色不存在: {role}")

    permissions = payload.permissions
    manager = _permission_manager()
    if manager is None or not hasattr(manager, "set_role_permissions"):
        raise ServiceUnavailableError("权限管理器（permission_manager）尚未就绪")
    try:
        result = manager.set_role_permissions(role, permissions)
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("更新角色权限失败: %s", exc)
        raise BusinessError(f"更新角色权限失败: {exc}") from exc
    if isinstance(result, dict):
        return result
    return {"role": role, "permissions": permissions}


# ---------------------------------------------------------------------------
# 审批
# ---------------------------------------------------------------------------
def list_approvals(status: str | None = None) -> list[dict[str, Any]]:
    manager = _approval_manager()
    if manager is None:
        return []
    try:
        items = manager.list(status) if status else manager.list()
        return list(items or [])
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询审批列表失败: %s", exc)
        return []


def decide_approval(
    db: Any,
    approval_no: str,
    approved: bool,
    *,
    decided_by: str = "human",
    comment: str | None = None,
) -> dict[str, Any]:
    manager = _approval_manager()
    if manager is None:
        raise ServiceUnavailableError("审批管理器（approval_manager）尚未就绪")

    try:
        approval = manager.decide(
            approval_no,
            approved,
            decided_by=decided_by,
            comment=comment,
        )
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("审批操作失败 %s: %s", approval_no, exc)
        raise BusinessError(f"审批操作失败: {exc}") from exc

    _publish_decision(approval_no, approved, approval)
    _sync_task_status(db, approval, approved)
    return approval if isinstance(approval, dict) else {"approval_no": approval_no}


def _publish_decision(approval_no: str, approved: bool, approval: Any) -> None:
    manager = _resolve(("app.harness.event_manager",), "event_manager")
    if manager is None:
        return
    payload: dict[str, Any] = {"approval_no": approval_no, "approved": approved}
    if isinstance(approval, dict):
        payload["task_no"] = approval.get("task_no")
        payload["tool_name"] = approval.get("tool_name")
    try:
        manager.publish(
            "approval.decided",
            payload,
            source="permission_service",
            correlation_id=(approval.get("task_no") if isinstance(approval, dict) else None),
        )
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.debug("发布审批事件失败: %s", exc)


def _sync_task_status(db: Any, approval: Any, approved: bool) -> None:
    """审批同意/拒绝后，若关联任务处于 waiting_approval 则推进状态（失败忽略）。"""
    if not isinstance(approval, dict):
        return
    arguments = approval.get("arguments") or {}
    if not isinstance(arguments, dict):
        arguments = {}
    task_no = approval.get("task_no") or arguments.get("task_no")
    task_id = approval.get("task_id") or arguments.get("task_id")

    try:
        task = None
        if task_no:
            task = db.execute(
                select(Task).where(Task.task_no == str(task_no))
            ).scalar_one_or_none()
        if task is None and task_id:
            try:
                task = db.get(Task, int(task_id))
            except (TypeError, ValueError):
                task = None
        if task is None or task.status != TaskStatus.WAITING_APPROVAL:
            return
        task.status = TaskStatus.RUNNING if approved else TaskStatus.CANCELLED
        if not approved:
            task.error = "审批被拒绝"
            task.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("审批后同步任务状态失败（已忽略）: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass


__all__ = [
    "list_roles",
    "get_role_permissions",
    "update_role_permissions",
    "list_approvals",
    "decide_approval",
]
