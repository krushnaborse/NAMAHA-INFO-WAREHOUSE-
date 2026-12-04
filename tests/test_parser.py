"""Shipping label barcode & OCR parser tests."""

from fastapi.testclient import TestClient

from app.services.label_parser import SYNTHETIC_SAMPLE_LABELS, parse_shipping_label


def test_barcode_only_does_not_invent_customer_or_product():
    parsed = parse_shipping_label(barcode_data="FMPP1234567890", ocr_raw_text=None)
    assert parsed.platform == "Flipkart"
    assert parsed.awb_number == "FMPP1234567890"
    assert parsed.customer_name is None
    assert parsed.customer_address is None
    assert parsed.customer_phone is None
    assert parsed.product_name is None
    assert parsed.sku is None
    assert parsed.selling_price is None
    assert parsed.verification_status == "Needs Review"
    assert len(parsed.missing_fields) >= 4


def test_flipkart_synthetic_label_parsing():
    sample = SYNTHETIC_SAMPLE_LABELS[0]
    parsed = parse_shipping_label(
        barcode_data=sample["barcode_data"],
        ocr_raw_text=sample["ocr_raw_text"],
    )
    assert parsed.platform == "Flipkart"
    assert parsed.order_id == "OD431298765432109800"
    assert parsed.awb_number == "FMPP9876543210"
    assert parsed.customer_name == "Aarav Sharma (SAMPLE)"
    assert "Pune" in (parsed.customer_address or "")
    assert parsed.customer_phone == "9876501234"
    assert parsed.sku == "NAMAHA-POLO-NVY-L"
    assert parsed.quantity == 1
    assert str(parsed.selling_price) == "499.00"
    # Raw OCR parse must NEVER auto-verify
    assert parsed.verification_status == "Needs Review"


def test_meesho_synthetic_label_parsing():
    sample = SYNTHETIC_SAMPLE_LABELS[1]
    parsed = parse_shipping_label(
        barcode_data=sample["barcode_data"],
        ocr_raw_text=sample["ocr_raw_text"],
    )
    assert parsed.platform == "Meesho"
    assert parsed.order_id == "583920194827_1"
    assert parsed.awb_number == "VL998877665544"
    assert parsed.customer_name == "Priya Verma (SAMPLE)"
    assert "Jaipur" in (parsed.customer_address or "")
    assert parsed.sku == "KRT-FLR-M-09"
    assert parsed.quantity == 2
    assert str(parsed.selling_price) == "798.00"
    assert parsed.verification_status == "Needs Review"


def test_partial_blurry_label_leaves_missing_fields_blank():
    sample = SYNTHETIC_SAMPLE_LABELS[2]
    parsed = parse_shipping_label(
        barcode_data=sample["barcode_data"],
        ocr_raw_text=sample["ocr_raw_text"],
    )
    assert parsed.platform == "Unknown"
    assert parsed.awb_number == "881122334455"
    assert parsed.order_id is None
    assert parsed.product_name is None
    assert parsed.sku is None
    assert parsed.selling_price is None
    assert parsed.verification_status == "Needs Review"
    assert "platform" in parsed.missing_fields


def test_scanner_samples_and_parse_endpoint(auth_client: TestClient):
    samples_resp = auth_client.get("/api/scanner/samples")
    assert samples_resp.status_code == 200
    assert len(samples_resp.json()["samples"]) == 3

    parse_resp = auth_client.post(
        "/api/scanner/parse-label",
        json={
            "barcode_data": "VL998877665544",
            "ocr_raw_text": "Meesho\nSub Order No: 123456789\nSKU: TEST-SKU\nQty: 1",
        },
    )
    assert parse_resp.status_code == 200
    data = parse_resp.json()
    assert data["platform"] == "Meesho"
    assert data["order_id"] == "123456789"
    assert data["verification_status"] == "Needs Review"
