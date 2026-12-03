"""工单数据结构：创建、更新、分配、流转、关闭与统计。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import TicketPriority, TicketStatus


class TicketCreate(BaseModel):
    """创建工单请求。支持手动创建，以及从投诉/会话来源创建。"""

    title: str | None = Field(None, max_length=255, description="标题，来源为投诉时可留空")
    description: str | None = Field(None, description="描述，来源为投诉时可留空")
    category: str = Field("other", max_length=64)
    priority: str | None = Field(None, description="优先级，留空按来源/严重程度推断")
    status: str = Field(TicketStatus.OPEN, max_length=32)
    source: str = Field("manual", max_length=32, description="来源: manual/complaint/chat")
    customer_id: int | None = Field(None, gt=0)
    order_id: int | None = Field(None, gt=0)
    assignee_id: int | None = Field(None, gt=0)
    tags: list[str] = Field(default_factory=list)
    sla_due_at: datetime | None = None
    complaint_id: int | None = Field(None, gt=0, description="从投诉创建时的投诉 ID")
    conversation_id: int | None = Field(None, gt=0, description="从会话创建时的会话 ID")

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, value: str | None) -> str | None:
        """校验优先级取值。"""
        if value is not None and value not in TicketPriority.ALL:
            raise ValueError(f"优先级不合法，可选: {', '.join(TicketPriority.ALL)}")
        return value

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str) -> str:
        """校验工单状态取值。"""
        if value not in TicketStatus.ALL:
            raise ValueError(f"工单状态不合法，可选: {', '.join(TicketStatus.ALL)}")
        return value


class TicketUpdate(BaseModel):
    """更新工单请求（关闭后不可修改）。"""

    title: str | None = Field(None, max_length=255)
    description: str | None = None
    category: str | None = Field(None, max_length=64)
    priority: str | None = None
    status: str | None = None
    assignee_id: int | None = Field(None, gt=0)
    tags: list[str] | None = None
    sla_due_at: datetime | None = None

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, value: str | None) -> str | None:
        """校验优先级取值。"""
        if value is not None and value not in TicketPriority.ALL:
            raise ValueError(f"优先级不合法，可选: {', '.join(TicketPriority.ALL)}")
        return value

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str | None) -> str | None:
        """校验工单状态取值。"""
        if value is not None and value not in TicketStatus.ALL:
            raise ValueError(f"工单状态不合法，可选: {', '.join(TicketStatus.ALL)}")
        return value


class TicketOut(BaseModel):
    """工单输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_no: str
    title: str
    description: str
    category: str = "other"
    priority: str = "normal"
    status: str = "open"
    source: str = "manual"
    customer_id: int | None = None
    order_id: int | None = None
    assignee_id: int | None = None
    creator_id: int | None = None
    tags: list[str] | None = None
    sla_due_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TicketAssignRequest(BaseModel):
    """分配工单请求。"""

    assignee_id: int = Field(..., gt=0, description="受理人用户 ID")
    remark: str | None = Field(None, max_length=500)


class TicketStatusRequest(BaseModel):
    """工单状态流转请求。"""

    status: str = Field(..., description="目标状态")
    remark: str | None = Field(None, max_length=500)

    @field_validator("status")
    @classmethod
    def _check_status(cls, value: str) -> str:
        """校验工单状态取值。"""
        if value not in TicketStatus.ALL:
            raise ValueError(f"工单状态不合法，可选: {', '.join(TicketStatus.ALL)}")
        return value


class TicketCloseRequest(BaseModel):
    """关闭工单请求。"""

    resolution: str | None = Field(None, max_length=1000, description="处理结论")
    remark: str | None = Field(None, max_length=500)


class TicketActionResponse(BaseModel):
    """工单操作（分配/流转/关闭）结果。"""

    ticket_id: int
    ticket_no: str
    status: str
    assignee_id: int | None = None
    message: str = "操作成功"


class TicketStatsOut(BaseModel):
    """工单统计概览。"""

    total: int = 0
    by_status: dict[str, int] = Field(default_factory=dict)
    by_priority: dict[str, int] = Field(default_factory=dict)
    today_created: int = 0
    avg_handling_hours: float = 0
    sla_overdue: int = 0
    open_count: int = 0
    closed_count: int = 0
