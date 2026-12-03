"""权限统一管理：角色权限的查询、覆盖设置与快照。

以内存为准（进程内即时生效），数据库只作为可选持久化增强：
DB 不可用时所有操作仍然可用，只记录一次 warning。
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any

from app.core.constants import Roles
from app.core.exceptions import ForbiddenError
from app.harness.permission_manager.access_policy import (
    DEFAULT_ROLE_POLICIES,
    ROLE_LEVELS,
    matches_any,
    permissions_for,
)
from app.harness.permission_manager.permission_checker import (
    PermissionChecker,
    permission_checker,
)

logger = logging.getLogger(__name__)


def _utcnow_iso() -> str:
    """当前 UTC ISO 时间。"""
    return datetime.now(timezone.utc).isoformat()


class PermissionManager:
    """权限管理器：运行时覆盖 + 默认策略。"""

    def __init__(self, checker: PermissionChecker | None = None) -> None:
        self._lock = threading.RLock()
        self._checker = checker or permission_checker
        self._overrides: dict[str, list[str]] = {}
        self._updated_at: dict[str, str] = {}
        self._db_warned = False

    # ------------------------------------------------------------------ 策略
    def _patterns(self, role: str) -> list[str]:
        """获取角色当前生效的权限模式（覆盖优先）。"""
        with self._lock:
            if role in self._overrides:
                return list(self._overrides[role])
        return permissions_for(role)

    def is_allowed(self, role: str, resource: str, action: str = "execute") -> bool:
        """判断角色是否允许对资源执行某动作。

        会同时匹配 ``resource:action``、``resource``、``tool:resource``
        等常见写法，兼容工具名与业务资源两种调用方式。
        """
        try:
            role = str(role or "")
            resource = str(resource or "")
            action = str(action or "execute")
            if role == Roles.ADMIN:
                return True
            if not resource:
                return True
            patterns = self._patterns(role)
            # 同时匹配 ``resource:action``、``resource`` 与单独动作，
            # 便于业务资源与工具名两种调用方式复用同一套策略。
            candidates = [f"{resource}:{action}", resource, action]
            seen: set[str] = set()
            for candidate in candidates:
                if not candidate or candidate in seen:
                    continue
                seen.add(candidate)
                if matches_any(patterns, candidate):
                    return True
            return False
        except Exception:  # pragma: no cover
            return False

    def require(self, role: str, resource: str, action: str = "execute") -> None:
        """校验权限，失败抛出 :class:`ForbiddenError`。"""
        if not self.is_allowed(role, resource, action):
            raise ForbiddenError(f"角色 {role or 'unknown'} 无权执行 {resource}:{action}")

    def check(
        self,
        role: str,
        permission: str,
        context: dict[str, Any] | None = None,
    ) -> bool:
        """带上下文的权限检查（转发 PermissionChecker）。"""
        return self._checker.check(role, permission, context)

    # ------------------------------------------------------------------ 查询
    def get_role_permissions(self, role: str) -> dict[str, Any]:
        """获取角色权限详情（供权限管理页使用）。"""
        role = str(role or "")
        with self._lock:
            overridden = role in self._overrides
            updated_at = self._updated_at.get(role)
            patterns = list(
                self._overrides.get(role) or permissions_for(role)
            )
        default_patterns = permissions_for(role)
        label = role
        try:
            from app.harness.permission_manager.role_manager import role_manager

            meta = role_manager.get_role(role)
            if meta:
                label = str(meta.get("label") or role)
        except Exception:  # pragma: no cover - 角色模块异常不影响权限查询
            pass
        return {
            "role": role,
            "label": label,
            "level": ROLE_LEVELS.get(role, 0),
            "permissions": patterns,
            "default_permissions": default_patterns,
            "allow_all": "*" in patterns,
            "source": "override" if overridden else "default",
            "updated_at": updated_at,
            "exists": role in DEFAULT_ROLE_POLICIES or overridden,
        }

    def set_role_permissions(self, role: str, permissions: dict[str, Any]) -> dict[str, Any]:
        """设置角色权限（支持 ``{"permissions": [...]}`` 或权限开关字典）。"""
        role = str(role or "").strip()
        if not role:
            raise ValueError("角色名称不能为空")
        if permissions is None:
            permissions = {}
        if isinstance(permissions, dict):
            raw = permissions.get("permissions")
            if isinstance(raw, (list, tuple)):
                patterns = [str(item) for item in raw if str(item).strip()]
            elif permissions.get("allow_all"):
                patterns = ["*"]
            else:
                patterns = [
                    str(key)
                    for key, value in permissions.items()
                    if value and key not in {"role", "label", "updated_at"}
                ]
        elif isinstance(permissions, (list, tuple)):
            patterns = [str(item) for item in permissions if str(item).strip()]
        else:
            raise ValueError("permissions 必须是字典或列表")

        patterns = list(dict.fromkeys(patterns))
        with self._lock:
            self._overrides[role] = patterns
            self._updated_at[role] = _utcnow_iso()
        self._persist_db(role, patterns)
        logger.info("已更新角色权限: %s -> %s 条规则", role, len(patterns))
        return self.get_role_permissions(role)

    def reset_role_permissions(self, role: str) -> dict[str, Any]:
        """恢复角色默认策略。"""
        role = str(role or "")
        with self._lock:
            self._overrides.pop(role, None)
            self._updated_at.pop(role, None)
        return self.get_role_permissions(role)

    # ------------------------------------------------------------------ 持久化
    def _persist_db(self, role: str, patterns: list[str]) -> None:
        """尽力把权限策略写入数据库（失败静默降级）。"""
        try:
            from sqlalchemy import delete

            from app.database.postgres.connection import session_scope
            from app.database.postgres.models.permission import Permission

            with session_scope() as session:
                session.execute(delete(Permission).where(Permission.role == role))
                session.add(
                    Permission(
                        role=role,
                        resource="__policy__",
                        action="*",
                        effect="allow",
                        conditions={"permissions": patterns},
                        description="Harness 角色权限策略",
                    )
                )
        except Exception as exc:  # pragma: no cover - 依赖数据库环境
            if not self._db_warned:
                self._db_warned = True
                logger.warning("角色权限入库不可用，已仅保留内存策略: %s", exc)

    def reload_from_db(self) -> int:
        """从数据库加载已有权限策略（可选增强）。"""
        try:
            from sqlalchemy import select

            from app.database.postgres.connection import session_scope
            from app.database.postgres.models.permission import Permission

            with session_scope() as session:
                rows = list(
                    session.scalars(
                        select(Permission).where(Permission.resource == "__policy__")
                    )
                )
            loaded = 0
            for row in rows:
                conditions = row.conditions or {}
                patterns = conditions.get("permissions")
                if isinstance(patterns, list):
                    with self._lock:
                        self._overrides[row.role] = [str(item) for item in patterns]
                        self._updated_at[row.role] = _utcnow_iso()
                    loaded += 1
            return loaded
        except Exception as exc:  # pragma: no cover - 依赖数据库环境
            if not self._db_warned:
                self._db_warned = True
                logger.warning("角色权限读取失败，使用默认策略: %s", exc)
            return 0

    # ------------------------------------------------------------------ 快照
    def snapshot(self) -> dict[str, Any]:
        """权限体系快照（角色 + 默认策略 + 覆盖项）。"""
        roles = sorted(
            set(DEFAULT_ROLE_POLICIES) | set(self._overrides),
        )
        with self._lock:
            overrides = {key: list(value) for key, value in self._overrides.items()}
        return {
            "roles": {role: self.get_role_permissions(role) for role in roles},
            "policies": {key: list(value) for key, value in DEFAULT_ROLE_POLICIES.items()},
            "overrides": overrides,
            "count": len(roles),
            "updated_at": _utcnow_iso(),
        }


# 全局单例：其它模块直接 ``from app.harness.permission_manager.permission_manager import permission_manager``
permission_manager = PermissionManager()
