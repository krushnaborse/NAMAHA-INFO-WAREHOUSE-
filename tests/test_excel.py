"""OpenPyXL Excel export format, column headers, freeze panes, and filters tests."""

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.services.excel_service import EXCEL_HEADERS


def test_excel_export_structure_and_filters(auth_client: TestClient):
    auth_client.post(
        "/api/orders",
        json={
            "platform": "Flipkart",
            "order_id": "OD555111000",
            "awb_number": "FMPP555111000",
            "customer_name": "=HYPERLINK(\"http://evil\",\"TestBuyer\")",  # formula injection test
            "customer_phone": "9876543210",
            "customer_address": "12 MG Road, Pune",
            "product_name": "Cotton Shirt",
            "sku": "SHIRT-01",
            "quantity": 2,
            "selling_price": "799.50",
            "barcode_data": "FMPP555111000",
            "confirm_verified": True,
        },
    )
    auth_client.post(
        "/api/orders",
        json={
            "platform": "Meesho",
            "order_id": "MS444222111",
            "awb_number": "VL444222111",
            "customer_name": "Ananya Sample",
            "quantity": 1,
            "selling_price": "399.00",
            "confirm_verified": False,
        },
    )

    # Export all orders
    resp = auth_client.get("/api/export/excel?scope=all")
    assert resp.status_code == 200
    assert (
        resp.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment; filename=" in resp.headers["content-disposition"]

    wb = load_workbook(BytesIO(resp.content))
    ws = wb["Orders"]

    # Verify exact 14 column headers
    headers = [ws.cell(row=1, column=i).value for i in range(1, 15)]
    assert headers == EXCEL_HEADERS
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:N3"
    assert ws.max_row == 3

    # Check formula injection sanitization & data formatting
    row_values = [ws.cell(row=2, column=i).value for i in range(1, 15)]
    assert row_values[0] == 1
    assert ws.cell(row=2, column=13).number_format == "yyyy-mm-dd hh:mm"

    # Find Flipkart row and check formula prefix escaped
    fk_row = 2 if ws.cell(row=2, column=2).value == "Flipkart" else 3
    assert ws.cell(row=fk_row, column=5).value.startswith("'")
    assert ws.cell(row=fk_row, column=11).value == 799.5

    # Export Flipkart only
    fk_resp = auth_client.get("/api/export/excel?scope=today&platform=Flipkart")
    assert fk_resp.status_code == 200
    wb_fk = load_workbook(BytesIO(fk_resp.content))
    ws_fk = wb_fk["Orders"]
    assert ws_fk.max_row == 2
    assert ws_fk.cell(row=2, column=2).value == "Flipkart"

    # Range export without dates gives 400
    bad_range = auth_client.get("/api/export/excel?scope=range")
    assert bad_range.status_code == 400
