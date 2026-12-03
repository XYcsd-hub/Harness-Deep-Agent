"""Harness 管理接口：只读聚合 Runtime/Lifecycle/Tool/Permission/Memory/Skill/Event/State。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.core.response import ok
from app.dependencies import CurrentUser
from app.services import monitor_service

router = APIRouter(prefix="/harness", tags=["Harness"])


@router.get("/overview", summary="Harness 总览")
def overview(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_overview())


@router.get("/runtime", summary="运行时状态")
def runtime(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_runtime())


@router.get("/lifecycle", summary="生命周期快照")
def lifecycle(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_lifecycle())


@router.get("/tools", summary="工具注册表快照")
def tools(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_tools())


@router.get("/permissions", summary="权限与审批快照")
def permissions(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_permissions())


@router.get("/memory", summary="记忆管理器快照")
def memory(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_memory())


@router.get("/skills", summary="技能快照")
def skills(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_skills())


@router.get("/events", summary="最近事件")
def events(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_events())


@router.get("/state", summary="状态管理器快照")
def state(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.harness_state())


__all__ = ["router"]
