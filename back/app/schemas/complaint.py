"""投诉数据结构：创建、输出、分析与处理。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ComplaintCreate(BaseModel):
    """创建投诉请求。"""

    customer_id: int = Field(..., gt=0)
    order_id: int | None = Field(None, gt=0)
    category: str | None = Field(None, max_length=64, description="分类，留空自动识别")
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    severity: str | None = Field(None, max_length=16, description="严重程度，留空自动判断")
    status: str = Field("open", max_length=32)


class ComplaintUpdate(BaseModel):
    """更新投诉请求。"""

    category: str | None = Field(None, max_length=64)
    title: str | None = Field(None, max_length=255)
    content: str | None = None
    severity: str | None = Field(None, max_length=16)
    status: str | None = Field(None, max_length=32)
    solution: str | None = None
    handler_id: int | None = None


class ComplaintOut(BaseModel):
    """投诉输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_no: str
    customer_id: int
    order_id: int | None = None
    ticket_id: int | None = None
    category: str = "other"
    title: str
    content: str
    sentiment: str | None = None
    severity: str = "normal"
    analysis: dict[str, Any] | None = None
    solution: str | None = None
    status: str = "open"
    handler_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ComplaintAnalyzeResponse(BaseModel):
    """投诉分析结果。"""

    complaint_id: int
    complaint_no: str
    category: str
    category_label: str
    sentiment: str
    severity: str
    suggestions: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    summary: str = ""
    confidence: float = 0.0
    llm_used: bool = False
    analyzed_at: datetime | None = None


class ComplaintHandleRequest(BaseModel):
    """投诉处理请求。"""

    solution: str = Field(..., min_length=1, description="处理方案")
    status: str = Field("resolved", max_length=32, description="处理后状态")
    handler_id: int | None = Field(None, description="处理人，留空取当前用户")


class ComplaintHandleResponse(BaseModel):
    """投诉处理结果。"""

    complaint_id: int
    complaint_no: str
    status: str
    solution: str
    message: str = "投诉已处理"
