"""知识库服务：知识文档上传/文本导入/删除/检索/统计，全部委托 RAGService。"""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any

from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import ValidationError
from app.schemas.knowledge import (
    DocumentOut,
    KnowledgeSearchRequest,
    TextIngestRequest,
)

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = {".txt", ".md", ".pdf", ".json", ".csv"}
_SAFE_NAME = re.compile(r"[^0-9A-Za-z\u4e00-\u9fa5._-]+")


def _rag_service() -> Any:
    try:
        from app.rag.rag_service import rag_service

        return rag_service
    except Exception:
        try:
            from app.rag import rag_service

            return rag_service
        except Exception as exc:  # pragma: no cover - 依赖环境
            logger.warning("RAGService 尚不可用: %s", exc)
            return None


# ---------------------------------------------------------------------------
# 文档
# ---------------------------------------------------------------------------
def list_documents() -> list[dict[str, Any]]:
    service = _rag_service()
    if service is None or not hasattr(service, "list_documents"):
        return []
    try:
        return [DocumentOut.model_validate(item).model_dump() for item in (service.list_documents() or [])]
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询知识文档失败: %s", exc)
        return []


def ingest_text(payload: TextIngestRequest) -> dict[str, Any]:
    service = _rag_service()
    metadata = dict(payload.metadata or {})
    if payload.title:
        metadata.setdefault("title", payload.title)
    if service is None or not hasattr(service, "ingest_text"):
        return {
            "success": False,
            "degraded": True,
            "error": "RAG 服务尚未就绪",
            "title": payload.title,
        }
    try:
        result = service.ingest_text(payload.text, metadata)
        return {"success": True, "result": result}
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("文本导入知识库失败: %s", exc)
        return {
            "success": False,
            "degraded": True,
            "error": f"{type(exc).__name__}: {exc}",
            "title": payload.title,
        }


def _safe_filename(filename: str | None) -> str:
    name = Path(filename or "upload.txt").name
    name = _SAFE_NAME.sub("_", name).strip("._") or "upload.txt"
    return name[:120]


async def ingest_upload(
    file: UploadFile, *, uploaded_by: str | None = None, title: str | None = None
) -> dict[str, Any]:
    """接收上传文件：校验后缀/大小 -> 落盘 -> 调用 RAG 入库。"""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValidationError(
            f"不支持的文件类型 {suffix or '(无后缀)'}，仅支持 "
            + " / ".join(sorted(ALLOWED_SUFFIXES))
        )

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValidationError("文件大小超过 20MB 限制")
    if not content:
        raise ValidationError("上传文件为空")

    upload_dir = Path(settings.knowledge_path) / "uploads"
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:  # pragma: no cover - 文件系统
        logger.warning("创建知识库上传目录失败: %s", exc)
        raise ValidationError(f"无法创建上传目录: {exc}") from exc

    safe_name = _safe_filename(file.filename)
    stored_name = f"{time.strftime('%Y%m%d%H%M%S')}_{safe_name}"
    target = upload_dir / stored_name
    try:
        target.write_bytes(content)
    except OSError as exc:  # pragma: no cover - 文件系统
        logger.warning("保存上传文件失败: %s", exc)
        raise ValidationError(f"保存上传文件失败: {exc}") from exc

    metadata: dict[str, Any] = {
        "filename": safe_name,
        "stored_name": stored_name,
        "content_type": file.content_type,
        "size": len(content),
    }
    if uploaded_by:
        metadata["uploaded_by"] = uploaded_by
    if title:
        metadata["title"] = title

    service = _rag_service()
    if service is None or not hasattr(service, "ingest_file"):
        return {
            "success": False,
            "degraded": True,
            "error": "RAG 服务尚未就绪，文件已保存但未入库",
            "filename": safe_name,
            "path": str(target),
        }
    try:
        result = service.ingest_file(str(target), metadata)
        return {
            "success": True,
            "filename": safe_name,
            "stored_name": stored_name,
            "path": str(target),
            "size": len(content),
            "result": result,
        }
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("文件入库失败: %s", exc)
        return {
            "success": False,
            "degraded": True,
            "error": f"{type(exc).__name__}: {exc}",
            "filename": safe_name,
            "path": str(target),
        }


def delete_document(doc_id: str) -> dict[str, Any]:
    service = _rag_service()
    if service is None or not hasattr(service, "delete_document"):
        return {"doc_id": doc_id, "deleted": False, "degraded": True, "error": "RAG 服务尚未就绪"}
    try:
        deleted = bool(service.delete_document(doc_id))
        return {"doc_id": doc_id, "deleted": deleted}
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("删除知识文档失败 %s: %s", doc_id, exc)
        return {
            "doc_id": doc_id,
            "deleted": False,
            "error": f"{type(exc).__name__}: {exc}",
        }


def search(payload: KnowledgeSearchRequest) -> list[dict[str, Any]]:
    service = _rag_service()
    if service is None or not hasattr(service, "search"):
        return []
    try:
        results = service.search(
            payload.query, top_k=payload.top_k, filters=payload.filters
        )
        return list(results or [])
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("知识检索失败: %s", exc)
        return []


def stats() -> dict[str, Any]:
    service = _rag_service()
    if service is None or not hasattr(service, "stats"):
        return {"document_count": 0, "chunk_count": 0, "degraded": True}
    try:
        data = service.stats()
        return data if isinstance(data, dict) else {"stats": data}
    except Exception as exc:  # pragma: no cover - 依赖环境
        logger.warning("查询知识库统计失败: %s", exc)
        return {
            "document_count": 0,
            "chunk_count": 0,
            "degraded": True,
            "error": f"{type(exc).__name__}: {exc}",
        }


__all__ = [
    "MAX_UPLOAD_BYTES",
    "ALLOWED_SUFFIXES",
    "list_documents",
    "ingest_text",
    "ingest_upload",
    "delete_document",
    "search",
    "stats",
]
