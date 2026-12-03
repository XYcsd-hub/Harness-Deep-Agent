"""知识库接口：文档列表/上传/文本导入/删除、检索与统计。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, UploadFile

from app.core.response import ok
from app.dependencies import OptionalUser
from app.schemas.knowledge import KnowledgeSearchRequest, TextIngestRequest
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["知识库"])


@router.get("/documents", summary="知识文档列表")
def list_documents(user: OptionalUser) -> dict[str, Any]:
    items = knowledge_service.list_documents()
    return ok({"items": items, "total": len(items)})


@router.post("/documents/upload", summary="上传知识文档")
async def upload_document(
    user: OptionalUser,
    file: UploadFile = File(..., description="知识文档（txt/md/pdf/json/csv，≤20MB）"),
    title: str | None = Form(default=None, description="文档标题"),
) -> dict[str, Any]:
    result = await knowledge_service.ingest_upload(
        file,
        uploaded_by=getattr(user, "username", None) if user else None,
        title=title,
    )
    return ok(result)


@router.post("/documents/text", summary="文本导入知识库")
def ingest_text(payload: TextIngestRequest, user: OptionalUser) -> dict[str, Any]:
    return ok(knowledge_service.ingest_text(payload))


@router.delete("/documents/{doc_id}", summary="删除知识文档")
def delete_document(doc_id: str, user: OptionalUser) -> dict[str, Any]:
    return ok(knowledge_service.delete_document(doc_id))


@router.post("/search", summary="知识检索")
def search(payload: KnowledgeSearchRequest, user: OptionalUser) -> dict[str, Any]:
    return ok(knowledge_service.search(payload))


@router.get("/stats", summary="知识库统计")
def stats(user: OptionalUser) -> dict[str, Any]:
    return ok(knowledge_service.stats())


__all__ = ["router"]
