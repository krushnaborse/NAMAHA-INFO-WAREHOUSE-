"""Image upload validation, page protection, PWA manifest, and security header tests."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def test_pages_redirect_when_unauthenticated_and_load_when_logged_in(client: TestClient):
    for path in ("/", "/dashboard", "/scan", "/orders", "/reports", "/settings"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/login"

    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "NAMAHA" in login_page.text

    # Authenticate
    client.post("/api/auth/login", json={"identifier": "seller", "password": "TestPass123!"})
    for path in ("/dashboard", "/scan", "/orders", "/reports", "/settings"):
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers["permissions-policy"].startswith("camera=(self)")
        assert r.headers["x-content-type-options"] == "nosniff"


def test_pwa_assets_and_health(client: TestClient):
    assert client.get("/health").status_code == 200
    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    assert manifest.json()["short_name"] == "NAMAHA Scan"
    assert client.get("/sw.js").status_code == 200


def test_image_upload_validation(auth_client: TestClient):
    # Valid JPEG upload
    buf = BytesIO()
    img = Image.new("RGB", (640, 480), color=(240, 240, 240))
    img.save(buf, format="JPEG")
    buf.seek(0)

    ok = auth_client.post(
        "/api/scanner/validate-image",
        files={"file": ("label.jpg", buf, "image/jpeg")},
    )
    assert ok.status_code == 200
    assert ok.json()["valid"] is True
    assert ok.json()["quality"] == "poor"  # flat solid image triggers contrast warning

    # Invalid file type rejected
    bad_type = auth_client.post(
        "/api/scanner/validate-image",
        files={"file": ("script.txt", BytesIO(b"not an image"), "text/plain")},
    )
    assert bad_type.status_code == 400
