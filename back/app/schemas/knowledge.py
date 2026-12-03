"""知识库相关的请求/响应数据结构。"""

from __future__ import annotations

from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


class DocumentOut(BaseModel):
    """知识文档结构（字段随 RAG 实现浮动，允许额外字段）。"""

    model_config = ConfigDict(extra="allow")

    id: str | None = None
    title: str | None = None
    source: str | None = None
    content: str | None = None
    chunk_count: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TextIngestRequest(BaseModel):
    """文本导入请求。

    兼容 ``text`` 与更直观的 ``content`` 两种字段名（前端表单使用 content）。
    """

    text: str | None = Field(default=None, min_length=1)
    content: str | None = Field(default=None, min_length=1)
    title: str | None = Field(default=None, max_length=255)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _fill_text(self) -> "TextIngestRequest":
        if not self.text and self.content:
            self.text = self.content
        if not self.text:
            raise ValueError("text 或 content 至少提供一个")
        return self


class KnowledgeSearchRequest(BaseModel):
    """知识检索请求。"""

    query: str = Field(..., min_length=1)
    top_k: int | None = Field(default=None, ge=1, le=50)
    filters: dict[str, Any] | None = None


class KnowledgeSearchResult(BaseModel):
    """知识检索结果条目。"""

    model_config = ConfigDict(extra="allow")

    content: str = ""
    score: float | None = None
    source: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeStatsOut(BaseModel):
    """知识库统计结构。"""

    model_config = ConfigDict(extra="allow")

    document_count: int = 0
    chunk_count: int = 0
    collection: str | None = None


__all__ = [
    "DocumentOut",
    "TextIngestRequest",
    "KnowledgeSearchRequest",
    "KnowledgeSearchResult",
    "KnowledgeStatsOut",
]
