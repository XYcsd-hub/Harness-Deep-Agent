"""业务接口冒烟测试（订单/工单/退款/物流）。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_orders(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/v1/orders", headers=auth_headers)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] >= 1
    assert data["items"][0]["order_no"]


def test_order_detail_and_timeline(client: TestClient, auth_headers: dict) -> None:
    listing = client.get("/api/v1/orders", headers=auth_headers).json()["data"]
    order_id = listing["items"][0]["id"]
    detail = client.get(f"/api/v1/orders/{order_id}", headers=auth_headers)
    assert detail.status_code == 200
    timeline = client.get(f"/api/v1/orders/{order_id}/timeline", headers=auth_headers)
    assert timeline.status_code == 200


def test_list_tickets_and_stats(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/v1/tickets", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total"] >= 1
    stats = client.get("/api/v1/tickets/stats/overview", headers=auth_headers)
    assert stats.status_code == 200


def test_ticket_create_and_assign(client: TestClient, auth_headers: dict) -> None:
    created = client.post(
        "/api/v1/tickets",
        headers=auth_headers,
        json={
            "title": "接口测试工单",
            "description": "由 pytest 创建",
            "category": "other",
            "priority": "normal",
            "source": "manual",
        },
    )
    assert created.status_code in (200, 201), created.text
    ticket = created.json()["data"]
    assigned = client.post(
        f"/api/v1/tickets/{ticket['id']}/assign",
        headers=auth_headers,
        json={"assignee_id": 2},
    )
    assert assigned.status_code == 200, assigned.text


def test_refund_eligibility(client: TestClient, auth_headers: dict) -> None:
    listing = client.get("/api/v1/orders", headers=auth_headers).json()["data"]
    order_id = listing["items"][0]["id"]
    response = client.post(
        "/api/v1/refunds/eligibility",
        headers=auth_headers,
        json={"order_id": order_id},
    )
    assert response.status_code == 200, response.text
    assert "eligible" in response.json()["data"]


def test_logistics_list(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/v1/logistics", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total"] >= 1


def test_customers_list(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/v1/customers", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total"] >= 1
