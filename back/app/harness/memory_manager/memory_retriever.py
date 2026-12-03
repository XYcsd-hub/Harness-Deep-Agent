"""记忆检索：向量语义检索 + 数据库关键词兜底，融合排序后返回。

Milvus 不可用时由 ``LongTermMemory`` 自动降级内存向量；
数据库不可用时仅使用向量结果，任何异常都只记录 warning。
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.core.constants import MemoryScope
from app.harness.memory_manager.long_term_memory import long_term_memory

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[a-zA-Z0-9_]+")


class MemoryRetriever:
    """记忆检索器：融合向量检索与关键词检索。"""

    def __init__(self, long_term: Any | None = None) -> None:
        self._long_term = long_term or long_term_memory
        self._db_warned = False

    # ------------------------------------------------------------------ 检索
    def retrieve(
        self, query: str, owner_id: str | None = None, top_k: int = 3
    ) -> list[dict[str, Any]]:
        """按查询语句检索记忆（向量优先，关键词补充）。"""
        query = str(query or "").strip()
        top_k = max(1, int(top_k or 3))
        if not query:
            return []

        results: list[dict[str, Any]] = []
        try:
            results.extend(
                self._long_term.search(query, owner_id=owner_id, top_k=top_k)
            )
        except Exception as exc:  # pragma: no cover - 长期记忆降级
            logger.warning("长期记忆检索失败: %s", exc)

        if len(results) < top_k:
            try:
                results.extend(
                    self.keyword_search(query, owner_id=owner_id, limit=top_k * 5)
                )
            except Exception as exc:  # pragma: no cover
                logger.warning("记忆关键词检索失败: %s", exc)

        deduped: dict[str, dict[str, Any]] = {}
        for item in results:
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            existing = deduped.get(content)
            if existing is None or float(item.get("score") or 0) > float(
                existing.get("score") or 0
            ):
                deduped[content] = item
        ordered = sorted(
            deduped.values(), key=lambda item: float(item.get("score") or 0), reverse=True
        )
        return ordered[:top_k]

    def keyword_search(
        self, query: str, owner_id: str | None = None, limit: int = 30
    ) -> list[dict[str, Any]]:
        """在 Memory 表中做关键词匹配（DB 不可用时返回空列表）。"""
        try:
            from sqlalchemy import select

            from app.database.postgres.connection import session_scope
            from app.database.postgres.models.memory import Memory

            scopes = [
                MemoryScope.LONG_TERM,
                MemoryScope.SUMMARY,
                MemoryScope.PROFILE,
            ]
            with session_scope() as session:
                stmt = select(Memory).where(Memory.scope.in_(scopes))
                if owner_id:
                    stmt = stmt.where(Memory.owner_id == str(owner_id))
                stmt = stmt.order_by(Memory.id.desc()).limit(max(1, int(limit or 30)))
                rows = list(session.scalars(stmt))
            results: list[dict[str, Any]] = []
            for row in rows:
                text = str(row.content or row.summary or "")
                score = self._keyword_score(query, text)
                if score <= 0:
                    continue
                results.append(
                    {
                        "id": f"db-{row.id}",
                        "content": text,
                        "score": round(score, 4),
                        "metadata": {
                            "scope": row.scope,
                            "owner_type": row.owner_type,
                            "owner_id": row.owner_id,
                            "importance": row.importance,
                        },
                        "source": "database",
                    }
                )
            return results
        except Exception as exc:  # pragma: no cover - 依赖数据库环境
            if not self._db_warned:
                self._db_warned = True
                logger.warning("记忆关键词检索不可用（DB 未就绪）: %s", exc)
            return []

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _keyword_score(query: str, text: str) -> float:
        """计算关键词重合度（0~1）。"""
        query_tokens = set(_TOKEN_RE.findall(str(query or "").lower()))
        if not query_tokens:
            return 0.0
        text_lower = str(text or "").lower()
        hits = sum(1 for token in query_tokens if token in text_lower)
        score = hits / len(query_tokens)
        if str(query or "").lower() in text_lower:
            score = min(1.0, score + 0.2)
        return score


# 全局单例
memory_retriever = MemoryRetriever()
