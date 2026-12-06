"""Image upload validation, direct page access, PWA manifest, and security header tests."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image


def test_pages_load_directly_without_login(client: TestClient):
    for path in ("/", "/login"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/dashboard"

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
    assert ok.json()["quality"] == "poor"

    bad_type = auth_client.post(
        "/api/scanner/validate-image",
        files={"file": ("script.txt", BytesIO(b"not an image"), "text/plain")},
    )
    assert bad_type.status_code == 400
