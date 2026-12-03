"""统一响应结构。"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 0
    message: str = "success"
    data: T | None = None


class PageData(BaseModel, Generic[T]):
    items: list[T] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 10
    pages: int = 0


def ok(data: Any = None, message: str = "success", code: int = 0) -> dict[str, Any]:
    return {"code": code, "message": message, "data": data}


def fail(
    message: str = "error", code: int = 40000, data: Any = None
) -> dict[str, Any]:
    return {"code": code, "message": message, "data": data}


def page_result(
    items: list[Any],
    total: int,
    page: int = 1,
    page_size: int = 10,
) -> PageData[Any]:
    pages = (total + page_size - 1) // page_size if page_size else 0
    return PageData(
        items=items, total=total, page=page, page_size=page_size, pages=pages
    )
