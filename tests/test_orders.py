"""Order CRUD, verification rules, duplicate protection, search, and reporting tests."""

from fastapi.testclient import TestClient


def test_create_order_verification_rules_and_persistence(auth_client: TestClient):
    # Unconfirmed order must save as Needs Review
    resp1 = auth_client.post(
        "/api/orders",
        json={
            "platform": "Flipkart",
            "order_id": "OD100000000000001",
            "awb_number": "FMPP1000000001",
            "customer_name": "Sample Buyer 1",
            "confirm_verified": False,
        },
    )
    assert resp1.status_code == 201
    o1 = resp1.json()
    assert o1["verification_status"] == "Needs Review"

    # Unknown platform cannot be Verified even if confirm_verified=True
    resp2 = auth_client.post(
        "/api/orders",
        json={
            "platform": "Unknown",
            "order_id": "UNK12345",
            "awb_number": "AWBUNK12345",
            "confirm_verified": True,
        },
    )
    assert resp2.status_code == 201
    assert resp2.json()["verification_status"] == "Needs Review"

    # Confirmed Flipkart order with tracking saves as Verified
    resp3 = auth_client.post(
        "/api/orders",
        json={
            "platform": "Meesho",
            "order_id": "MS999888777",
            "awb_number": "VL999888777",
            "customer_name": "Sample Buyer 2",
            "quantity": 2,
            "selling_price": "599.00",
            "confirm_verified": True,
        },
    )
    assert resp3.status_code == 201
    assert resp3.json()["verification_status"] == "Verified"


def test_duplicate_detection_awb_and_marketplace_order_id(auth_client: TestClient):
    base = auth_client.post(
        "/api/orders",
        json={
            "platform": "Flipkart",
            "order_id": "SHARED-ORDER-101",
            "awb_number": "AWB-UNIQUE-101",
            "confirm_verified": True,
        },
    )
    assert base.status_code == 201

    # Duplicate AWB rejected
    dup_awb = auth_client.post(
        "/api/orders",
        json={
            "platform": "Meesho",
            "order_id": "OTHER-ORDER-202",
            "awb_number": "awb-unique-101",  # case-insensitive
            "confirm_verified": True,
        },
    )
    assert dup_awb.status_code == 409

    # Duplicate (Flipkart, SHARED-ORDER-101) rejected
    dup_oid = auth_client.post(
        "/api/orders",
        json={
            "platform": "Flipkart",
            "order_id": "SHARED-ORDER-101",
            "awb_number": "AWB-DIFFERENT-999",
            "confirm_verified": True,
        },
    )
    assert dup_oid.status_code == 409

    # Same Order ID on Meesho (different marketplace) with different AWB IS allowed
    diff_plat = auth_client.post(
        "/api/orders",
        json={
            "platform": "Meesho",
            "order_id": "SHARED-ORDER-101",
            "awb_number": "AWB-MEESHO-101",
            "confirm_verified": True,
        },
    )
    assert diff_plat.status_code == 201

    # Check-duplicate preflight endpoint works
    chk = auth_client.post(
        "/api/orders/check-duplicate",
        json={"platform": "Flipkart", "order_id": "SHARED-ORDER-101", "awb_number": None},
    )
    assert chk.status_code == 200
    assert chk.json()["is_duplicate"] is True


def test_search_filter_edit_delete_and_reports(auth_client: TestClient):
    r1 = auth_client.post(
        "/api/orders",
        json={
            "platform": "Flipkart",
            "order_id": "OD777111222",
            "awb_number": "FMPP777111222",
            "customer_name": "Kiran Test",
            "sku": "SKU-FK-01",
            "quantity": 1,
            "selling_price": "350.00",
            "confirm_verified": True,
        },
    ).json()
    r2 = auth_client.post(
        "/api/orders",
        json={
            "platform": "Meesho",
            "order_id": "MS888333444",
            "awb_number": "VL888333444",
            "customer_name": "Meera Test",
            "sku": "SKU-MS-02",
            "quantity": 3,
            "selling_price": "999.00",
            "confirm_verified": False,
        },
    ).json()

    # Search by AWB
    by_awb = auth_client.get("/api/orders?search=FMPP777").json()
    assert by_awb["total"] == 1
    assert by_awb["items"][0]["id"] == r1["id"]

    # Filter by platform
    meesho_only = auth_client.get("/api/orders?platform=Meesho").json()
    assert meesho_only["total"] == 1
    assert meesho_only["items"][0]["id"] == r2["id"]

    # Update order to Verified
    upd = auth_client.put(
        f"/api/orders/{r2['id']}",
        json={
            "platform": "Meesho",
            "order_id": "MS888333444",
            "awb_number": "VL888333444",
            "customer_name": "Meera Test",
            "confirm_verified": True,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["verification_status"] == "Verified"

    # Dashboard & Reports reflect counts
    dash = auth_client.get("/api/reports/dashboard").json()
    assert dash["total_orders"] == 2
    assert dash["flipkart_orders"] == 1
    assert dash["meesho_orders"] == 1
    assert dash["needs_review_orders"] == 0

    rep = auth_client.get("/api/reports/summary").json()
    assert rep["total_orders"] == 2
    assert len(rep["daily_counts"]) >= 1
    assert len(rep["monthly_counts"]) >= 1

    # Delete order
    del_resp = auth_client.delete(f"/api/orders/{r1['id']}")
    assert del_resp.status_code == 200
    assert auth_client.get(f"/api/orders/{r1['id']}").status_code == 404
