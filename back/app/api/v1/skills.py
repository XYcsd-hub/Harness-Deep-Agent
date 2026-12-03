"""技能管理接口：技能列表、详情与重新加载。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.core.exceptions import NotFoundError
from app.core.response import ok
from app.dependencies import CurrentUser
from app.services import monitor_service

router = APIRouter(prefix="/skills", tags=["技能管理"])


@router.get("", summary="技能列表")
def list_skills(user: CurrentUser) -> dict[str, Any]:
    items = monitor_service.list_skills()
    return ok({"items": items, "total": len(items)})


@router.post("/reload", summary="重新加载技能")
def reload_skills(user: CurrentUser) -> dict[str, Any]:
    items = monitor_service.reload_skills()
    return ok({"items": items, "total": len(items)})


@router.get("/{name}", summary="技能详情")
def get_skill(name: str, user: CurrentUser) -> dict[str, Any]:
    skill = monitor_service.get_skill(name)
    if skill is None:
        raise NotFoundError(f"技能不存在: {name}")
    return ok(skill)


__all__ = ["router"]
