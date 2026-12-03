"""工单管理接口：创建、分配、状态流转、关闭与统计。"""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.core.constants import Roles
from app.core.response import ApiResponse, PageData, ok, page_result
from app.dependencies import CurrentUser, DbSession, Pagination, StaffUser
from app.schemas.ticket import (
    TicketActionResponse,
    TicketAssignRequest,
    TicketCloseRequest,
    TicketCreate,
    TicketOut,
    TicketStatsOut,
    TicketStatusRequest,
    TicketUpdate,
)
from app.services.customer_service import CustomerService
from app.services.ticket_service import TicketService

router = APIRouter(prefix="/tickets", tags=["工单管理"])


@router.get("", response_model=ApiResponse[PageData[TicketOut]], summary="工单列表")
def list_tickets(
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
    status_filter: str | None = Query(None, alias="status", description="工单状态"),
    priority: str | None = Query(None, description="优先级"),
    category: str | None = Query(None, description="分类"),
    assignee_id: int | None = Query(None, description="受理人 ID"),
    customer_id: int | None = Query(None, description="客户 ID"),
    keyword: str | None = Query(None, description="工单号/标题"),
) -> dict:
    """分页查询工单；customer 角色仅能查看自己的工单。"""
    if current_user.role == Roles.CUSTOMER:
        own_id = CustomerService(db).get_customer_id_for_user(current_user)
        if own_id is not None:
            customer_id = own_id
    items, total = TicketService(db).list_tickets(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status_filter,
        priority=priority,
        category=category,
        assignee_id=assignee_id,
        customer_id=customer_id,
        keyword=keyword,
    )
    return ok(
        page_result(
            [TicketOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.post(
    "",
    response_model=ApiResponse[TicketOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建工单",
)
def create_ticket(payload: TicketCreate, db: DbSession, staff: StaffUser) -> dict:
    """创建工单，自动生成编号、优先级与 SLA；支持投诉/会话来源。"""
    ticket = TicketService(db).create_ticket(payload, creator_id=staff.id)
    return ok(TicketOut.model_validate(ticket))


@router.get(
    "/stats/overview",
    response_model=ApiResponse[TicketStatsOut],
    summary="工单统计概览",
)
def ticket_stats(db: DbSession, staff: StaffUser) -> dict:
    """返回各状态/优先级数量、今日新增、平均处理时长与 SLA 超时数。"""
    return ok(TicketService(db).stats_overview())


@router.get("/{ticket_id}", response_model=ApiResponse[TicketOut], summary="工单详情")
def get_ticket(ticket_id: int, db: DbSession, current_user: CurrentUser) -> dict:
    """按 ID 查询工单。"""
    ticket = TicketService(db).get_ticket(ticket_id)
    CustomerService(db).assert_customer_access(current_user, ticket.customer_id)
    return ok(TicketOut.model_validate(ticket))


@router.put("/{ticket_id}", response_model=ApiResponse[TicketOut], summary="更新工单")
def update_ticket(
    ticket_id: int, payload: TicketUpdate, db: DbSession, staff: StaffUser
) -> dict:
    """更新工单；已关闭工单不可修改。"""
    ticket = TicketService(db).update_ticket(ticket_id, payload)
    return ok(TicketOut.model_validate(ticket))


@router.post(
    "/{ticket_id}/assign",
    response_model=ApiResponse[TicketActionResponse],
    summary="分配工单",
)
def assign_ticket(
    ticket_id: int, payload: TicketAssignRequest, db: DbSession, staff: StaffUser
) -> dict:
    """将工单分配给管理员/客服。"""
    ticket = TicketService(db).assign(ticket_id, payload)
    return ok(
        TicketActionResponse(
            ticket_id=ticket.id,
            ticket_no=ticket.ticket_no,
            status=ticket.status,
            assignee_id=ticket.assignee_id,
            message="工单已分配",
        )
    )


@router.post(
    "/{ticket_id}/status",
    response_model=ApiResponse[TicketActionResponse],
    summary="工单状态流转",
)
def change_ticket_status(
    ticket_id: int, payload: TicketStatusRequest, db: DbSession, staff: StaffUser
) -> dict:
    """按合法流转规则变更工单状态。"""
    ticket = TicketService(db).change_status(ticket_id, payload)
    return ok(
        TicketActionResponse(
            ticket_id=ticket.id,
            ticket_no=ticket.ticket_no,
            status=ticket.status,
            assignee_id=ticket.assignee_id,
            message="工单状态已更新",
        )
    )


@router.post(
    "/{ticket_id}/close",
    response_model=ApiResponse[TicketActionResponse],
    summary="关闭工单",
)
def close_ticket(
    ticket_id: int,
    db: DbSession,
    staff: StaffUser,
    payload: TicketCloseRequest | None = None,
) -> dict:
    """关闭工单；已关闭工单不可再次关闭或修改。"""
    ticket = TicketService(db).close_ticket(ticket_id, payload)
    return ok(
        TicketActionResponse(
            ticket_id=ticket.id,
            ticket_no=ticket.ticket_no,
            status=ticket.status,
            assignee_id=ticket.assignee_id,
            message="工单已关闭",
        )
    )
