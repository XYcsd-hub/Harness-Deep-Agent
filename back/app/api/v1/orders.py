"""订单管理接口：查询、创建、修改、取消与状态时间线。"""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.core.constants import Roles
from app.core.response import ApiResponse, PageData, ok, page_result
from app.dependencies import CurrentUser, DbSession, Pagination, StaffUser
from app.schemas.order import (
    OrderCancelRequest,
    OrderCancelResponse,
    OrderCreate,
    OrderOut,
    OrderTimelineResponse,
    OrderUpdate,
)
from app.services.customer_service import CustomerService
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["订单管理"])


@router.get("", response_model=ApiResponse[PageData[OrderOut]], summary="订单列表")
def list_orders(
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
    status_filter: str | None = Query(None, alias="status", description="订单状态"),
    customer_id: int | None = Query(None, description="客户 ID"),
    keyword: str | None = Query(None, description="订单号/客户手机号/姓名"),
) -> dict:
    """分页查询订单；customer 角色自动限制为自己的订单。"""
    if current_user.role == Roles.CUSTOMER:
        own_id = CustomerService(db).get_customer_id_for_user(current_user)
        if own_id is not None:
            customer_id = own_id
    items, total = OrderService(db).list_orders(
        page=pagination.page,
        page_size=pagination.page_size,
        status=status_filter,
        customer_id=customer_id,
        keyword=keyword,
    )
    return ok(
        page_result(
            [OrderOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.post(
    "",
    response_model=ApiResponse[OrderOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建订单",
)
def create_order(payload: OrderCreate, db: DbSession, staff: StaffUser) -> dict:
    """创建订单，订单号为空时自动生成。"""
    order = OrderService(db).create_order(payload)
    return ok(OrderOut.model_validate(order))


@router.get("/{order_id}", response_model=ApiResponse[OrderOut], summary="订单详情")
def get_order(order_id: int, db: DbSession, current_user: CurrentUser) -> dict:
    """按 ID 查询订单。"""
    service = OrderService(db)
    order = service.get_order(order_id)
    CustomerService(db).assert_customer_access(current_user, order.customer_id)
    return ok(OrderOut.model_validate(order))


@router.put("/{order_id}", response_model=ApiResponse[OrderOut], summary="更新订单")
def update_order(
    order_id: int, payload: OrderUpdate, db: DbSession, staff: StaffUser
) -> dict:
    """修改订单。"""
    order = OrderService(db).update_order(order_id, payload)
    return ok(OrderOut.model_validate(order))


@router.post(
    "/{order_id}/cancel",
    response_model=ApiResponse[OrderCancelResponse],
    summary="取消订单",
)
def cancel_order(
    order_id: int,
    db: DbSession,
    staff: StaffUser,
    payload: OrderCancelRequest | None = None,
) -> dict:
    """取消订单：仅待付款/已付款订单允许取消。"""
    result = OrderService(db).cancel_order(order_id, payload)
    return ok(result)


@router.get(
    "/{order_id}/timeline",
    response_model=ApiResponse[OrderTimelineResponse],
    summary="订单状态时间线",
)
def get_order_timeline(
    order_id: int, db: DbSession, current_user: CurrentUser
) -> dict:
    """返回订单状态节点数组。"""
    service = OrderService(db)
    order = service.get_order(order_id)
    CustomerService(db).assert_customer_access(current_user, order.customer_id)
    return ok(service.get_timeline(order_id))
