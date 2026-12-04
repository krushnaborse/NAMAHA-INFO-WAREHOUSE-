"""OpenPyXL Excel export generator for seller orders."""

from datetime import datetime, timezone
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.config import get_settings
from app.models.order import Order

EXCEL_HEADERS = [
    "Sr. No.",
    "Platform",
    "Order ID",
    "AWB Number",
    "Customer Name",
    "Customer Phone",
    "Customer Address",
    "Product Name",
    "SKU",
    "Quantity",
    "Selling Price",
    "Barcode Data",
    "Scan Date",
    "Verification Status",
]

COLUMN_WIDTHS = {
    1: 9,    # Sr. No.
    2: 13,   # Platform
    3: 24,   # Order ID
    4: 22,   # AWB Number
    5: 24,   # Customer Name
    6: 16,   # Customer Phone
    7: 42,   # Customer Address
    8: 34,   # Product Name
    9: 20,   # SKU
    10: 11,  # Quantity
    11: 15,  # Selling Price
    12: 26,  # Barcode Data
    13: 20,  # Scan Date
    14: 20,  # Verification Status
}


def _safe_excel_text(value: str | None) -> str:
    """Prevent spreadsheet formula injection while preserving legitimate text."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return f"'{text}"
    return text


def _to_local_naive_datetime(dt: datetime) -> datetime:
    settings = get_settings()
    try:
        tz = ZoneInfo(settings.app_timezone)
    except Exception:
        tz = ZoneInfo("UTC")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).replace(tzinfo=None)


def generate_orders_workbook_bytes(orders: list[Order]) -> bytes:
    """Build a formatted .xlsx workbook in memory for the provided orders."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"

    # Styling definitions (Navy & clean white theme matching NAMAHA)
    header_fill = PatternFill(start_color="0F2942", end_color="0F2942", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    verified_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    verified_font = Font(name="Calibri", size=10, bold=True, color="166534")
    review_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    review_font = Font(name="Calibri", size=10, bold=True, color="92400E")

    thin_side = Side(border_style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    body_font = Font(name="Calibri", size=10, color="0F172A")

    # Header row
    ws.append(EXCEL_HEADERS)
    ws.row_dimensions[1].height = 28
    for col_idx in range(1, len(EXCEL_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_alignment
        cell.border = cell_border

    # Data rows
    for idx, order in enumerate(orders, start=1):
        row_num = idx + 1
        local_scan_dt = _to_local_naive_datetime(order.scan_date)
        selling_price_val = float(order.selling_price) if order.selling_price is not None else None

        row_values = [
            idx,
            _safe_excel_text(order.platform),
            _safe_excel_text(order.order_id),
            _safe_excel_text(order.awb_number),
            _safe_excel_text(order.customer_name),
            _safe_excel_text(order.customer_phone),
            _safe_excel_text(order.customer_address),
            _safe_excel_text(order.product_name),
            _safe_excel_text(order.sku),
            order.quantity,
            selling_price_val,
            _safe_excel_text(order.barcode_data),
            local_scan_dt,
            _safe_excel_text(order.verification_status),
        ]
        ws.append(row_values)

        is_even = idx % 2 == 0
        for col_idx in range(1, len(EXCEL_HEADERS) + 1):
            cell = ws.cell(row=row_num, column=col_idx)
            cell.font = body_font
            cell.border = cell_border
            if is_even:
                cell.fill = zebra_fill

            if col_idx in (1, 10):
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.number_format = "#,##0"
            elif col_idx == 11:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00"
            elif col_idx == 13:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.number_format = "yyyy-mm-dd hh:mm"
            elif col_idx in (7, 8, 12):
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            elif col_idx == 14:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if order.verification_status == "Verified":
                    cell.fill = verified_fill
                    cell.font = verified_font
                else:
                    cell.fill = review_fill
                    cell.font = review_font
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Apply column widths
    for col_idx, width in COLUMN_WIDTHS.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # Freeze header row and enable AutoFilter across all columns & rows
    ws.freeze_panes = "A2"
    last_row = max(1, len(orders) + 1)
    last_col_letter = get_column_letter(len(EXCEL_HEADERS))
    ws.auto_filter.ref = f"A1:{last_col_letter}{last_row}"

    ws.views.sheetView[0].showGridLines = True

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output.getvalue()
