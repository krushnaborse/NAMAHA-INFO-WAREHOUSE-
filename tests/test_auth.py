"""Authentication and seller settings tests."""

from fastapi.testclient import TestClient


def test_protected_endpoints_require_auth(client: TestClient):
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/reports/dashboard").status_code == 401
    assert client.get("/api/export/excel").status_code == 401
    assert client.post("/api/scanner/parse-label", json={"barcode_data": "123"}).status_code == 401


def test_login_with_username_and_email_and_logout(client: TestClient):
    # Invalid password fails
    bad = client.post("/api/auth/login", json={"identifier": "seller", "password": "wrong"})
    assert bad.status_code == 401

    # Login by email works
    ok = client.post("/api/auth/login", json={"identifier": "seller@example.com", "password": "TestPass123!"})
    assert ok.status_code == 200
    assert ok.json()["user"]["username"] == "seller"

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "seller@example.com"

    # Logout clears session
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_update_profile_and_change_password(auth_client: TestClient):
    prof = auth_client.put(
        "/api/auth/profile",
        json={"store_name": "NAMAHA Updated", "email": "updated@example.com"},
    )
    assert prof.status_code == 200
    assert prof.json()["store_name"] == "NAMAHA Updated"

    pw = auth_client.post(
        "/api/auth/change-password",
        json={"current_password": "TestPass123!", "new_password": "NewSecurePassword9!"},
    )
    assert pw.status_code == 200

    auth_client.post("/api/auth/logout")
    relogin = auth_client.post(
        "/api/auth/login",
        json={"identifier": "seller", "password": "NewSecurePassword9!"},
    )
    assert relogin.status_code == 200
