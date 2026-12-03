"""智能客服对话相关的请求/响应数据结构。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    """对话/补全请求：会话标识优先使用 ``conversation_id``。"""

    message: str = Field(..., min_length=1, description="用户消息内容")
    session_id: str | None = Field(default=None, description="会话标识")
    conversation_id: int | None = Field(default=None, description="会话主键")
    customer_id: int | None = Field(default=None, description="客户主键")
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")


class ConversationCreate(BaseModel):
    """创建会话请求。"""

    title: str | None = Field(default=None, max_length=255, description="会话标题")
    channel: str = Field(default="web", max_length=32, description="来源渠道")
    customer_id: int | None = Field(default=None, description="客户主键")
    user_id: int | None = Field(default=None, description="用户主键")
    extra: dict[str, Any] = Field(default_factory=dict, description="扩展信息")


class ConversationOut(BaseModel):
    """会话响应结构。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_no: str
    customer_id: int | None = None
    user_id: int | None = None
    channel: str = "web"
    title: str | None = None
    status: str = "active"
    summary: str | None = None
    last_message_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageOut(BaseModel):
    """消息响应结构（``meta`` 对应数据库 ``metadata`` 列）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    role: str
    content: str | None = None
    tool_calls: list[Any] | None = None
    tool_call_id: str | None = None
    meta: dict[str, Any] | None = None
    tokens: int = 0
    created_at: datetime | None = None


class ChatStreamEvent(BaseModel):
    """SSE 事件体（``data:`` 后的 JSON）。"""

    type: str = "message"
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: str | None = None


__all__ = [
    "ChatRequest",
    "ConversationCreate",
    "ConversationOut",
    "MessageOut",
    "ChatStreamEvent",
]
