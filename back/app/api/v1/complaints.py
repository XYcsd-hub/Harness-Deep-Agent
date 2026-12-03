"""投诉管理接口：投诉列表、创建、详情、分析与处理。"""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.core.constants import Roles
from app.core.response import ApiResponse, PageData, ok, page_result
from app.dependencies import CurrentUser, DbSession, Pagination, StaffUser
from app.schemas.complaint import (
    ComplaintAnalyzeResponse,
    ComplaintCreate,
    ComplaintHandleRequest,
    ComplaintHandleResponse,
    ComplaintOut,
)
from app.services.complaint_service import ComplaintService
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/complaints", tags=["投诉管理"])


@router.get("", response_model=ApiResponse[PageData[ComplaintOut]], summary="投诉列表")
def list_complaints(
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
    status_filter: str | None = Query(None, alias="status", description="投诉状态"),
    category: str | None = Query(None, description="投诉分类"),
    severity: str | None = Query(None, description="严重程度"),
    customer_id: int | None = Query(None, description="客户 ID"),
    keyword: str | None = Query(None, description="投诉编号/标题/内容"),
) -> dict:
    """分页查询投诉记录；customer 角色仅能查看自己的投诉。"""
    if current_user.role == Roles.CUSTOMER:
        own_id = CustomerService(db).get_customer_id_for_user(current_user)
        if own_id is not None:
            customer_id = own_id
    items, total = ComplaintService(db).list_complaints(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status_filter,
        category=category,
        severity=severity,
        customer_id=customer_id,
        keyword=keyword,
    )
    return ok(
        page_result(
            [ComplaintOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.post(
    "",
    response_model=ApiResponse[ComplaintOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建投诉",
)
def create_complaint(payload: ComplaintCreate, db: DbSession, staff: StaffUser) -> dict:
    """创建投诉，自动生成投诉编号并做初步分类。"""
    complaint = ComplaintService(db).create_complaint(payload)
    return ok(ComplaintOut.model_validate(complaint))


@router.get(
    "/{complaint_id}", response_model=ApiResponse[ComplaintOut], summary="投诉详情"
)
def get_complaint(
    complaint_id: int, db: DbSession, current_user: CurrentUser
) -> dict:
    """按 ID 查询投诉记录。"""
    service = ComplaintService(db)
    complaint = service.get_complaint(complaint_id)
    CustomerService(db).assert_customer_access(current_user, complaint.customer_id)
    return ok(ComplaintOut.model_validate(complaint))


@router.post(
    "/{complaint_id}/analyze",
    response_model=ApiResponse[ComplaintAnalyzeResponse],
    summary="分析投诉",
)
def analyze_complaint(
    complaint_id: int, db: DbSession, staff: StaffUser
) -> dict:
    """规则分析投诉分类、情绪、严重程度并生成处理建议（可选 LLM 增强）。"""
    result = ComplaintService(db).analyze(complaint_id)
    return ok(result)


@router.post(
    "/{complaint_id}/handle",
    response_model=ApiResponse[ComplaintHandleResponse],
    summary="处理投诉",
)
def handle_complaint(
    complaint_id: int,
    payload: ComplaintHandleRequest,
    db: DbSession,
    staff: StaffUser,
) -> dict:
    """写入处理方案并更新投诉状态。"""
    result = ComplaintService(db).handle(complaint_id, payload, handler=staff)
    return ok(result)
