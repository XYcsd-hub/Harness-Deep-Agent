"""客户数据结构：资料维护、会员信息与历史记录聚合。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.complaint import ComplaintOut
from app.schemas.order import OrderOut
from app.schemas.refund import RefundOut
from app.schemas.ticket import TicketOut


class CustomerCreate(BaseModel):
    """创建客户请求。"""

    customer_no: str | None = Field(None, max_length=32, description="客户编号，留空自动生成")
    user_id: int | None = Field(None, gt=0, description="关联登录用户")
    name: str = Field(..., min_length=1, max_length=64)
    phone: str | None = Field(None, max_length=32)
    email: str | None = Field(None, max_length=128)
    gender: str | None = Field(None, max_length=16)
    member_level: str = Field("normal", max_length=32)
    points: int = Field(0, ge=0)
    total_spent: float = Field(0, ge=0)
    tags: list[str] = Field(default_factory=list)
    remark: str | None = None
    last_contact_at: datetime | None = None


class CustomerUpdate(BaseModel):
    """更新客户请求。"""

    user_id: int | None = Field(None, gt=0)
    name: str | None = Field(None, min_length=1, max_length=64)
    phone: str | None = Field(None, max_length=32)
    email: str | None = Field(None, max_length=128)
    gender: str | None = Field(None, max_length=16)
    member_level: str | None = Field(None, max_length=32)
    points: int | None = Field(None, ge=0)
    total_spent: float | None = Field(None, ge=0)
    tags: list[str] | None = None
    remark: str | None = None
    last_contact_at: datetime | None = None


class CustomerOut(BaseModel):
    """客户输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_no: str
    user_id: int | None = None
    name: str
    phone: str | None = None
    email: str | None = None
    gender: str | None = None
    member_level: str = "normal"
    points: int = 0
    total_spent: float = 0
    tags: list[str] | None = None
    remark: str | None = None
    last_contact_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CustomerHistoryOut(BaseModel):
    """客户历史记录聚合（无数据时均为空数组）。"""

    customer: CustomerOut
    orders: list[OrderOut] = Field(default_factory=list)
    tickets: list[TicketOut] = Field(default_factory=list)
    refunds: list[RefundOut] = Field(default_factory=list)
    complaints: list[ComplaintOut] = Field(default_factory=list)
