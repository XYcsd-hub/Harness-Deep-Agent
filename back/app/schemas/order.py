"""订单数据结构：创建、更新、输出与状态时间线。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import OrderStatus


class OrderCreate(BaseModel):
    """创建订单请求。"""

    order_no: str | None = Field(None, max_length=64, description="订单号，留空自动生成")
    customer_id: int = Field(..., gt=0, description="客户 ID")
    status: str = Field(OrderStatus.PENDING_PAYMENT, description="订单状态")
    total_amount: float = Field(0, ge=0, description="订单总额")
    discount_amount: float = Field(0, ge=0, description="优惠金额")
    payable_amount: float | None = Field(None, ge=0, description="应付金额，留空自动计算")
    currency: str = Field("CNY", max_length=8)
    payment_method: str | None = Field(None, max_length=32)
    receiver_name: str | None = Field(None, max_length=64)
    receiver_phone: str | None = Field(None, max_length=32)
    shipping_address: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] = Field(default_factory=list)
    remark: str | None = None
    placed_at: datetime | None = None

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str) -> str:
        """校验订单状态取值。"""
        if value not in OrderStatus.ALL:
            raise ValueError(f"订单状态不合法，可选: {', '.join(OrderStatus.ALL)}")
        return value


class OrderUpdate(BaseModel):
    """更新订单请求（字段均可选）。"""

    status: str | None = None
    total_amount: float | None = Field(None, ge=0)
    discount_amount: float | None = Field(None, ge=0)
    payable_amount: float | None = Field(None, ge=0)
    payment_method: str | None = Field(None, max_length=32)
    receiver_name: str | None = Field(None, max_length=64)
    receiver_phone: str | None = Field(None, max_length=32)
    shipping_address: dict[str, Any] | None = None
    items: list[dict[str, Any]] | None = None
    remark: str | None = None

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str | None) -> str | None:
        """校验订单状态取值。"""
        if value is not None and value not in OrderStatus.ALL:
            raise ValueError(f"订单状态不合法，可选: {', '.join(OrderStatus.ALL)}")
        return value


class OrderOut(BaseModel):
    """订单输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    customer_id: int
    status: str
    total_amount: float = 0
    discount_amount: float = 0
    payable_amount: float = 0
    currency: str = "CNY"
    payment_method: str | None = None
    receiver_name: str | None = None
    receiver_phone: str | None = None
    shipping_address: dict[str, Any] | None = None
    items: list[dict[str, Any]] | None = None
    remark: str | None = None
    placed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OrderCancelRequest(BaseModel):
    """取消订单请求。"""

    reason: str | None = Field(None, max_length=255, description="取消原因")


class OrderCancelResponse(BaseModel):
    """取消订单结果。"""

    order_id: int
    order_no: str
    status: str
    message: str = "订单已取消"


class TimelineNode(BaseModel):
    """订单时间线节点。"""

    status: str
    label: str
    timestamp: datetime | None = None
    description: str | None = None
    completed: bool = False


class OrderTimelineResponse(BaseModel):
    """订单状态时间线。"""

    order_id: int
    order_no: str
    current_status: str
    nodes: list[TimelineNode] = Field(default_factory=list)
