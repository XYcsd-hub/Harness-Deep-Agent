"""权限与审批接口：角色权限读取/更新、审批单查询与同意/拒绝。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.core.response import ok
from app.dependencies import CurrentUser, DbSession
from app.schemas.permission import ApprovalDecisionRequest, RolePermissionsUpdate
from app.services import permission_service

router = APIRouter(prefix="/permissions", tags=["权限与审批"])


@router.get("/roles", summary="角色列表")
def list_roles(user: CurrentUser) -> dict[str, Any]:
    roles = permission_service.list_roles()
    return ok({"items": roles, "total": len(roles)})


@router.get("/roles/{role}/permissions", summary="角色权限")
def get_role_permissions(role: str, user: CurrentUser) -> dict[str, Any]:
    return ok(permission_service.get_role_permissions(role))


@router.put("/roles/{role}/permissions", summary="更新角色权限")
def update_role_permissions(
    role: str, payload: RolePermissionsUpdate, user: CurrentUser
) -> dict[str, Any]:
    return ok(permission_service.update_role_permissions(role, payload))


@router.get("/approvals", summary="审批列表")
def list_approvals(
    user: CurrentUser,
    status: str | None = Query(default=None, description="审批状态"),
) -> dict[str, Any]:
    items = permission_service.list_approvals(status)
    return ok({"items": items, "total": len(items)})


@router.post("/approvals/{approval_no}/approve", summary="同意审批")
def approve(
    approval_no: str,
    payload: ApprovalDecisionRequest,
    db: DbSession,
    user: CurrentUser,
) -> dict[str, Any]:
    result = permission_service.decide_approval(
        db,
        approval_no,
        True,
        decided_by=payload.decided_by,
        comment=payload.comment,
    )
    return ok(result)


@router.post("/approvals/{approval_no}/reject", summary="拒绝审批")
def reject(
    approval_no: str,
    payload: ApprovalDecisionRequest,
    db: DbSession,
    user: CurrentUser,
) -> dict[str, Any]:
    result = permission_service.decide_approval(
        db,
        approval_no,
        False,
        decided_by=payload.decided_by,
        comment=payload.comment,
    )
    return ok(result)


__all__ = ["router"]
