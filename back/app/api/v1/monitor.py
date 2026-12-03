"""系统监控接口：运行概览、任务/工具/事件监控、执行日志与性能指标。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.core.response import ok
from app.dependencies import CurrentUser
from app.services import monitor_service

router = APIRouter(prefix="/monitor", tags=["系统监控"])


@router.get("/overview", summary="监控总览")
async def overview(user: CurrentUser) -> dict[str, Any]:
    return ok(await monitor_service.monitor_overview())


@router.get("/tasks", summary="任务监控")
async def tasks(
    user: CurrentUser,
    status: str | None = Query(default=None, description="任务状态"),
    limit: int = Query(default=20, ge=1, le=200, description="返回条数"),
) -> dict[str, Any]:
    return ok(await monitor_service.monitor_tasks(status=status, limit=limit))


@router.get("/tools", summary="工具调用监控")
def tools(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.monitor_tools())


@router.get("/events", summary="事件监控")
def events(
    user: CurrentUser,
    event_type: str | None = Query(default=None, description="事件类型"),
    limit: int = Query(default=50, ge=1, le=500, description="返回条数"),
) -> dict[str, Any]:
    return ok(monitor_service.monitor_events(event_type=event_type, limit=limit))


@router.get("/logs", summary="执行日志")
def logs(
    user: CurrentUser,
    level: str | None = Query(default=None, description="日志级别过滤，如 ERROR"),
    limit: int = Query(default=200, ge=1, le=2000, description="尾部行数"),
) -> dict[str, Any]:
    return ok(monitor_service.monitor_logs(level=level, limit=limit))


@router.get("/metrics", summary="性能指标")
def metrics(user: CurrentUser) -> dict[str, Any]:
    return ok(monitor_service.monitor_metrics())


__all__ = ["router"]
