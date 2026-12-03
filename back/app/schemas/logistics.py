"""物流数据结构：物流单输出、轨迹查询与异常上报。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LogisticsCreate(BaseModel):
    """创建物流单请求（内部/工具使用）。"""

    tracking_no: str | None = Field(None, max_length=64)
    order_id: int = Field(..., gt=0)
    carrier: str = Field("unknown", max_length=64)
    carrier_phone: str | None = Field(None, max_length=32)
    status: str = Field("pending", max_length=32)
    current_location: str | None = Field(None, max_length=255)
    events: list[dict[str, Any]] = Field(default_factory=list)
    is_abnormal: bool = False
    estimated_delivery_at: datetime | None = None
    delivered_at: datetime | None = None


class LogisticsUpdate(BaseModel):
    """更新物流单请求。"""

    carrier: str | None = Field(None, max_length=64)
    carrier_phone: str | None = Field(None, max_length=32)
    status: str | None = Field(None, max_length=32)
    current_location: str | None = Field(None, max_length=255)
    events: list[dict[str, Any]] | None = None
    is_abnormal: bool | None = None
    estimated_delivery_at: datetime | None = None
    delivered_at: datetime | None = None


class LogisticsOut(BaseModel):
    """物流单输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tracking_no: str
    order_id: int
    carrier: str = "unknown"
    carrier_phone: str | None = None
    status: str = "pending"
    current_location: str | None = None
    events: list[dict[str, Any]] | None = None
    is_abnormal: bool = False
    estimated_delivery_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TrackingResponse(BaseModel):
    """按运单号/订单号查询物流轨迹的结果。"""

    logistics_id: int
    tracking_no: str
    order_id: int
    order_no: str | None = None
    carrier: str = "unknown"
    carrier_phone: str | None = None
    status: str = "pending"
    current_location: str | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    is_abnormal: bool = False
    estimated_delivery_at: datetime | None = None
    delivered_at: datetime | None = None


class ReportIssueRequest(BaseModel):
    """上报物流异常请求。"""

    issue_type: str = Field("other", max_length=64, description="异常类型，如 delay/lost/damaged")
    description: str = Field(..., min_length=1, max_length=500, description="异常描述")
    location: str | None = Field(None, max_length=255, description="发生地点")
    occurred_at: datetime | None = Field(None, description="发生时间，留空取当前时间")


class ReportIssueResponse(BaseModel):
    """物流异常上报结果。"""

    logistics_id: int
    tracking_no: str
    is_abnormal: bool
    status: str
    events: list[dict[str, Any]] = Field(default_factory=list)
    message: str = "物流异常已上报"
