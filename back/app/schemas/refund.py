"""退款数据结构：资格判断、申请、审核与输出。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import RefundStatus


class RefundCreate(BaseModel):
    """创建退款申请请求。"""

    order_id: int = Field(..., gt=0, description="订单 ID")
    amount: float | None = Field(None, gt=0, description="退款金额，留空使用建议金额")
    reason: str = Field(..., min_length=1, max_length=255, description="退款原因")
    description: str | None = Field(None, description="补充说明")


class RefundUpdate(BaseModel):
    """更新退款申请请求（管理端）。"""

    amount: float | None = Field(None, gt=0)
    reason: str | None = Field(None, max_length=255)
    description: str | None = None
    status: str | None = None
    review_remark: str | None = None

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str | None) -> str | None:
        """校验退款状态取值。"""
        if value is not None and value not in RefundStatus.ALL:
            raise ValueError(f"退款状态不合法，可选: {', '.join(RefundStatus.ALL)}")
        return value


class RefundOut(BaseModel):
    """退款输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    refund_no: str
    order_id: int
    customer_id: int
    amount: float = 0
    reason: str
    description: str | None = None
    status: str = "pending"
    eligibility: dict[str, Any] | None = None
    reviewer_id: int | None = None
    review_remark: str | None = None
    refunded_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RefundEligibilityRequest(BaseModel):
    """退款资格查询请求。"""

    order_id: int = Field(..., gt=0)
    reason: str | None = Field(None, max_length=255, description="拟退款原因，可选")


class RefundEligibilityOut(BaseModel):
    """退款资格判断结果。"""

    order_id: int
    order_no: str
    order_status: str
    eligible: bool
    reasons: list[str] = Field(default_factory=list)
    suggested_amount: float = 0
    max_refundable_amount: float = 0
    delivered_at: datetime | None = None
    days_since_delivery: int | None = None
    policy: dict[str, Any] = Field(default_factory=dict)
    order_status_before: str | None = None


class RefundReviewRequest(BaseModel):
    """退款审批请求。"""

    remark: str | None = Field(None, max_length=500, description="审核意见")
    amount: float | None = Field(None, gt=0, description="核准金额，留空按申请金额")


class RefundReviewResponse(BaseModel):
    """退款审批结果。"""

    refund_id: int
    refund_no: str
    status: str
    order_id: int
    order_status: str | None = None
    message: str = "操作成功"
