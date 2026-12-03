"""pytest 全局夹具。

测试使用独立 SQLite 数据库，不需要本地 PostgreSQL/Redis/Milvus。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "data" / "test_app.db"
TEST_DB.parent.mkdir(parents=True, exist_ok=True)
try:
    if TEST_DB.exists():
        TEST_DB.unlink()
except OSError:  # pragma: no cover - Windows 文件占用
    pass

# 必须在导入 app.core.config 之前设置
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["APP_ENV"] = "testing"
os.environ["DEBUG"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-32bytes!"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["AUTO_INIT_DB"] = "false"
os.environ["AUTO_SEED_DB"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    from app.database.postgres.connection import init_db

    assert init_db(create_all=True)
    from scripts.init_db import seed_data

    seed_data()
    yield


@pytest.fixture(scope="session")
def client() -> TestClient:
    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(scope="session")
def admin_token(client: TestClient) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["code"] == 0, payload
    return payload["data"]["access_token"]


@pytest.fixture(scope="session")
def auth_headers(admin_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token}"}
