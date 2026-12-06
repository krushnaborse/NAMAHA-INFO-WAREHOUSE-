"""Seller profile and direct-access tests (no login gate)."""

from fastapi.testclient import TestClient


def test_endpoints_accessible_directly_without_login(client: TestClient):
    assert client.get("/api/orders").status_code == 200
    assert client.get("/api/reports/dashboard").status_code == 200
    assert client.get("/api/export/excel").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_update_profile(auth_client: TestClient):
    prof = auth_client.put(
        "/api/auth/profile",
        json={"store_name": "NAMAHA Updated", "email": "updated@example.com"},
    )
    assert prof.status_code == 200
    assert prof.json()["store_name"] == "NAMAHA Updated"
    assert prof.json()["email"] == "updated@example.com"
