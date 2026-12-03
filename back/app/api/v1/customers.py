"""客户管理接口：客户资料、客户订单与历史记录。"""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.core.constants import Roles
from app.core.response import ApiResponse, PageData, ok, page_result
from app.dependencies import CurrentUser, DbSession, Pagination, StaffUser
from app.schemas.common import MessageResponse
from app.schemas.customer import (
    CustomerCreate,
    CustomerHistoryOut,
    CustomerOut,
    CustomerUpdate,
)
from app.schemas.order import OrderOut
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["客户管理"])


@router.get("", response_model=ApiResponse[PageData[CustomerOut]], summary="客户列表")
def list_customers(
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
    keyword: str | None = Query(None, description="姓名/手机号/客户编号关键字"),
    member_level: str | None = Query(None, description="会员等级"),
) -> dict:
    """分页查询客户；customer 角色仅能查看自己的客户档案。"""
    service = CustomerService(db)
    user_id = None
    if current_user.role == Roles.CUSTOMER:
        linked_id = service.get_customer_id_for_user(current_user)
        if linked_id is not None:
            user_id = current_user.id
    items, total = service.list_customers(
        page=pagination.page,
        page_size=pagination.page_size,
        keyword=keyword,
        member_level=member_level,
        user_id=user_id,
    )
    return ok(
        page_result(
            [CustomerOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.post(
    "",
    response_model=ApiResponse[CustomerOut],
    status_code=status.HTTP_201_CREATED,
    summary="创建客户",
)
def create_customer(payload: CustomerCreate, db: DbSession, staff: StaffUser) -> dict:
    """创建客户档案，编号为空时自动生成。"""
    customer = CustomerService(db).create_customer(payload)
    return ok(CustomerOut.model_validate(customer))


@router.get("/{customer_id}", response_model=ApiResponse[CustomerOut], summary="客户详情")
def get_customer(
    customer_id: int, db: DbSession, current_user: CurrentUser
) -> dict:
    """按 ID 查询客户；customer 角色仅能访问自己。"""
    service = CustomerService(db)
    service.assert_customer_access(current_user, customer_id)
    customer = service.get_customer(customer_id)
    return ok(CustomerOut.model_validate(customer))


@router.put("/{customer_id}", response_model=ApiResponse[CustomerOut], summary="更新客户")
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: DbSession,
    staff: StaffUser,
) -> dict:
    """更新客户资料。"""
    customer = CustomerService(db).update_customer(customer_id, payload)
    return ok(CustomerOut.model_validate(customer))


@router.delete(
    "/{customer_id}", response_model=ApiResponse[MessageResponse], summary="删除客户"
)
def delete_customer(customer_id: int, db: DbSession, staff: StaffUser) -> dict:
    """删除客户档案。"""
    CustomerService(db).delete_customer(customer_id)
    return ok(MessageResponse(message="客户已删除"))


@router.get(
    "/{customer_id}/orders",
    response_model=ApiResponse[PageData[OrderOut]],
    summary="客户订单",
)
def get_customer_orders(
    customer_id: int,
    db: DbSession,
    current_user: CurrentUser,
    pagination: Pagination,
) -> dict:
    """查询客户名下订单（分页）。"""
    service = CustomerService(db)
    service.assert_customer_access(current_user, customer_id)
    items, total = service.get_customer_orders(
        customer_id, page=pagination.page, page_size=pagination.page_size
    )
    return ok(
        page_result(
            [OrderOut.model_validate(item) for item in items],
            total,
            pagination.page,
            pagination.page_size,
        )
    )


@router.get(
    "/{customer_id}/history",
    response_model=ApiResponse[CustomerHistoryOut],
    summary="客户历史记录",
)
def get_customer_history(
    customer_id: int,
    db: DbSession,
    current_user: CurrentUser,
    limit: int = Query(5, ge=1, le=50, description="每类记录条数"),
) -> dict:
    """聚合客户最近订单、工单、退款与投诉。"""
    service = CustomerService(db)
    service.assert_customer_access(current_user, customer_id)
    history = service.get_history(customer_id, limit=limit)
    return ok(history)
