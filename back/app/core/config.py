"""全局配置。

配置项来源于环境变量与 ``back/.env``。文档确定的技术选型为
PostgreSQL / Redis / Milvus / Ollama & OpenAI 兼容接口，因此这里以
PostgreSQL 为主数据库，同时保留 ``DATABASE_URL`` 覆盖能力，便于本地
使用 SQLite 做快速验证与自动化测试。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """应用配置（大小写不敏感，自动读取 back/.env）。"""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------ 应用
    app_name: str = "智能客服与工单处理系统"
    app_version: str = "0.1.0"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"
    log_dir: str = "logs"

    # ------------------------------------------------------------------ 安全
    secret_key: str = "please-change-this-secret-key-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    refresh_token_expire_days: int = 7
    admin_username: str = "admin"
    admin_password: str = "admin123"
    admin_email: str = "admin@example.com"

    # ------------------------------------------------------------------ 跨域
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ------------------------------------------------------------------ 数据库
    database_url: str | None = None
    pg_url: str | None = None
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "customer_service"
    db_echo: bool = False
    db_pool_size: int = 10
    db_connect_timeout: int = 5
    auto_init_db: bool = False
    auto_seed_db: bool = False

    # ------------------------------------------------------------------ Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_database: int = 0
    redis_url: str | None = None

    # ------------------------------------------------------------------ Milvus
    milvus_uri: str | None = None
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_user: str = ""
    milvus_password: str = ""
    milvus_database: str = "default"
    milvus_collection: str = "customer_service_knowledge"
    embedding_dim: int = 1024

    # 兼容旧配置（Chroma 路径仅保留字段，不参与默认启动流程）
    chroma_url: str | None = None

    # ------------------------------------------------------------------ LLM
    llm_provider: Literal["mock", "openai", "ollama", "auto"] = "mock"
    llm_name: str = "deepseek-chat"
    llm_key: str = ""
    llm_url: str = "https://api.deepseek.com/v1"
    llm_temperature: float = 0.3
    llm_timeout: int = 60
    llm_max_tokens: int = 2048
    llm_mock_delay_ms: int = 20

    ollama_model: str = "qwen2.5:7b"
    ollama_base_url: str = "http://localhost:11434"

    # ------------------------------------------------------------------ 记忆
    window_memory_size: int = 6
    window_memory_expire: int = 3600
    short_term_prefix: str = "cs:memory:short:"
    summary_prefix: str = "cs:memory:summary:"

    # ------------------------------------------------------------------ RAG
    rag_top_k: int = 3
    rag_candidate_k: int = 10
    rag_max_doc_chars: int = 1500
    rag_max_context_chars: int = 6000
    reranker_model_path: str | None = None
    knowledge_dir: str = "data/knowledge"

    # ------------------------------------------------------------------ Agent
    max_concurrent_tasks: int = 5
    task_timeout_seconds: int = 300
    approval_ttl_seconds: int = 3600

    # ------------------------------------------------------------------ 邮件
    send_email: str | None = None
    send_email_code: str | None = None
    smtp_server: str = "smtp.qq.com"
    smtp_port: int = 465

    @field_validator("app_env", mode="before")
    @classmethod
    def _normalize_env(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip().lower()
            if value in {"dev", "local"}:
                return "development"
            if value in {"test", "pytest"}:
                return "testing"
            if value in {"prod"}:
                return "production"
        return value

    # ------------------------------------------------------------------ 派生属性
    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return origins or ["*"]

    @property
    def sqlalchemy_url(self) -> str:
        """最终使用的 SQLAlchemy 连接串（PostgreSQL 为默认选型）。"""
        raw = self.database_url or self.pg_url
        if raw:
            return self._normalize_database_url(raw)
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def effective_redis_url(self) -> str:
        if self.redis_url:
            return self.redis_url
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_database}"

    @property
    def effective_milvus_uri(self) -> str:
        if self.milvus_uri:
            return self.milvus_uri
        return f"http://{self.milvus_host}:{self.milvus_port}"

    @property
    def knowledge_path(self) -> Path:
        path = Path(self.knowledge_dir)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path

    @staticmethod
    def _normalize_database_url(url: str) -> str:
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
