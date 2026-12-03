"""认证接口测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_login_success(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["access_token"]
    assert data["user"]["role"] == "admin"


def test_login_by_email(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin@example.com", "password": "admin123"}
    )
    assert response.status_code == 200, response.text


def test_login_wrong_password(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "bad-password"}
    )
    assert response.status_code in (400, 401)


def test_me(client: TestClient, admin_token: str) -> None:
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert response.status_code == 200
    assert response.json()["data"]["username"] == "admin"


def test_me_without_token(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code in (401, 403)


def test_register_and_login(client: TestClient) -> None:
    payload = {
        "username": "tester01",
        "email": "tester01@example.com",
        "password": "tester123",
        "full_name": "测试用户",
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code in (200, 201), response.text
    login = client.post(
        "/api/v1/auth/login", json={"username": "tester01", "password": "tester123"}
    )
    assert login.status_code == 200, login.text
