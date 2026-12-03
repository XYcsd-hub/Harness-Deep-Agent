"""物流管理接口：物流列表、运单追踪与异常上报。"""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.core.constants import Roles
from app.core.response import ApiResponse, PageData, ok, page_result
from app.dependencies import CurrentUser, DbSession, Pagination, StaffUser
from app.schemas.logistics import (
    LogisticsOut,
    ReportIssueRequest,
    ReportIssueResponse,
    TrackingResponse,
)
from app.services.customer_service import CustomerService
from app.services.logistics_service import LogisticsService
from app.services.order_service import OrderService

router = APIRouter(prefix="/logistics", tags=["物流管理"])


@router.get("", response_model=ApiResponse[PageData[LogisticsOut]], summary="物流列表")
def list_logistics(
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
    status_filter: str | None = Query(None, alias="status", description="物流状态"),
    order_id: int | None = Query(None, description="订单 ID"),
    is_abnormal: bool | None = Query(None, description="是否异常"),
    keyword: str | None = Query(None, description="运单号/承运商/订单号"),
) -> dict:
    """分页查询物流单；customer 角色仅能查看自己订单的物流。"""
    customer_id = None
    if current_user.role == Roles.CUSTOMER:
        customer_id = CustomerService(db).get_customer_id_for_user(current_user)
    items, total = LogisticsService(db).list_logistics(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status_filter,
        order_id=order_id,
        customer_id=customer_id,
        is_abnormal=is_abnormal,
        keyword=keyword,
    )
    return ok(
        page_result(
            [LogisticsOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.get(
    "/track/{tracking_no}",
    response_model=ApiResponse[TrackingResponse],
    summary="按单号查询物流轨迹",
)
def track_logistics(
    tracking_no: str, db: DbSession, current_user: CurrentUser
) -> dict:
    """按运单号（兼容订单号）查询物流轨迹。"""
    result = LogisticsService(db).track(tracking_no)
    order = OrderService(db).get_order(result.order_id)
    CustomerService(db).assert_customer_access(current_user, order.customer_id)
    return ok(result)


@router.get("/{logistics_id}", response_model=ApiResponse[LogisticsOut], summary="物流详情")
def get_logistics(
    logistics_id: int, db: DbSession, current_user: CurrentUser
) -> dict:
    """按 ID 查询物流单。"""
    service = LogisticsService(db)
    logistics = service.get_logistics(logistics_id)
    order = OrderService(db).get_order(logistics.order_id)
    CustomerService(db).assert_customer_access(current_user, order.customer_id)
    return ok(LogisticsOut.model_validate(logistics))


@router.post(
    "/{logistics_id}/report-issue",
    response_model=ApiResponse[ReportIssueResponse],
    summary="上报物流异常",
)
def report_issue(
    logistics_id: int,
    payload: ReportIssueRequest,
    db: DbSession,
    staff: StaffUser,
) -> dict:
    """上报物流异常：标记异常并追加入事件轨迹。"""
    result = LogisticsService(db).report_issue(logistics_id, payload)
    return ok(result)
