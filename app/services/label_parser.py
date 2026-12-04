"""Flexible barcode and OCR shipping label parsing for Flipkart and Meesho.

Important rules enforced here:
1. Never invent missing information.
2. Never claim a barcode provides customer name, product, or selling price.
3. Leave uncertain or absent fields as None and flag verification_status as 'Needs Review'.
4. Keep Flipkart and Meesho parsers separate and adaptable as label formats evolve.
"""

from decimal import Decimal, InvalidOperation
import json
import re
from typing import Optional
from urllib.parse import parse_qs, urlparse

from app.schemas.order import ParsedLabelResponse, PlatformType

_STOP_ADDRESS_KEYWORDS = (
    "return address",
    "if undelivered",
    "sold by",
    "seller",
    "pickup",
    "gstin",
    "order id",
    "sub order",
    "awb",
    "tracking",
    "sku",
    "product",
    "description",
    "tax invoice",
    "hsn",
    "qty",
    "quantity",
    "total",
    "cod",
    "prepaid",
    "courier",
    "ekart",
    "valmo",
    "delhivery",
    "shadowfax",
    "xpressbees",
    "surface",
    "standard",
)

_PINCODE_RE = re.compile(r"\b[1-9]\d{5}\b")
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?)?([6-9]\d{9})\b")


def _clean_text(value: Optional[str]) -> str:
    if not value:
        return ""
    # Normalize line endings and strip excessive control chars while keeping line breaks
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))


def _non_empty_lines(text: str) -> list[str]:
    return [line.strip() for line in text.split("\n") if line.strip()]


def _parse_decimal(raw: Optional[str]) -> Optional[Decimal]:
    if not raw:
        return None
    cleaned = raw.replace(",", "").strip()
    try:
        val = Decimal(cleaned)
        if val < 0 or val > Decimal("9999999"):
            return None
        return val.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _parse_int(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    try:
        val = int(raw.strip())
        return val if 1 <= val <= 10000 else None
    except ValueError:
        return None


def parse_barcode_data(barcode_data: Optional[str]) -> dict:
    """Extract only information genuinely encoded in a shipping barcode."""
    raw = (barcode_data or "").strip()
    result: dict = {
        "barcode_data": raw or None,
        "awb_candidate": None,
        "order_id_candidate": None,
        "platform_hint": None,
    }
    if not raw:
        return result

    upper = raw.upper()

    # Check if JSON payload (some QR labels encode JSON)
    if raw.startswith("{") and raw.endswith("}"):
        try:
            payload = json.loads(raw)
            if isinstance(payload, dict):
                for key in ("awb", "awb_number", "tracking", "tracking_id", "waybill"):
                    if payload.get(key):
                        result["awb_candidate"] = str(payload[key]).strip()
                        break
                for key in ("order_id", "orderId", "sub_order_no", "subOrderId"):
                    if payload.get(key):
                        result["order_id_candidate"] = str(payload[key]).strip()
                        break
                plat = str(payload.get("platform", "")).lower()
                if "flipkart" in plat or "ekart" in plat:
                    result["platform_hint"] = "Flipkart"
                elif "meesho" in plat or "valmo" in plat:
                    result["platform_hint"] = "Meesho"
                return result
        except json.JSONDecodeError:
            pass

    # Check if URL payload with query parameters
    if raw.lower().startswith(("http://", "https://")):
        parsed = urlparse(raw)
        qs = parse_qs(parsed.query)
        for key in ("awb", "awb_number", "tracking", "waybill"):
            if qs.get(key):
                result["awb_candidate"] = qs[key][0].strip()
                break
        for key in ("order_id", "orderId", "sub_order_no"):
            if qs.get(key):
                result["order_id_candidate"] = qs[key][0].strip()
                break
        host = parsed.netloc.lower()
        if "flipkart" in host or "ekart" in host:
            result["platform_hint"] = "Flipkart"
        elif "meesho" in host or "valmo" in host:
            result["platform_hint"] = "Meesho"
        return result

    # Standard 1D parcel barcode (Code128 / Code39 / EAN) usually holds AWB / tracking reference
    if re.fullmatch(r"FMP[PC][A-Z0-9]{6,20}", upper):
        result["platform_hint"] = "Flipkart"
        result["awb_candidate"] = raw
    elif re.fullmatch(r"OD\d{14,22}", upper):
        result["platform_hint"] = "Flipkart"
        result["order_id_candidate"] = raw
    elif re.fullmatch(r"VL[A-Z0-9]{8,22}", upper):
        result["platform_hint"] = "Meesho"
        result["awb_candidate"] = raw
    elif re.fullmatch(r"[A-Za-z0-9\-_]{6,32}", raw):
        result["awb_candidate"] = raw

    return result


def detect_marketplace(
    ocr_text: str,
    barcode_info: dict,
    hint_platform: Optional[PlatformType] = None,
) -> tuple[PlatformType, str]:
    """Identify Flipkart vs Meesho conservatively from OCR text and barcode hints."""
    if hint_platform in ("Flipkart", "Meesho"):
        return hint_platform, "manual"

    lower = ocr_text.lower()
    flipkart_score = 0
    meesho_score = 0

    flipkart_markers = (
        "flipkart",
        "ekart",
        "e-kart",
        "instakart",
        "ordered through flipkart",
        "fmpp",
        "fmpc",
    )
    meesho_markers = (
        "meesho",
        "fashnear",
        "valmo",
        "sub order",
        "sub-order",
        "meesho.com",
    )

    for marker in flipkart_markers:
        if marker in lower:
            flipkart_score += 2
    if re.search(r"\bOD\d{14,22}\b", ocr_text, re.IGNORECASE):
        flipkart_score += 2

    for marker in meesho_markers:
        if marker in lower:
            meesho_score += 2

    if barcode_info.get("platform_hint") == "Flipkart":
        flipkart_score += 2
    elif barcode_info.get("platform_hint") == "Meesho":
        meesho_score += 2

    if flipkart_score > meesho_score and flipkart_score >= 2:
        confidence = "high" if flipkart_score >= 4 else "medium"
        return "Flipkart", confidence
    if meesho_score > flipkart_score and meesho_score >= 2:
        confidence = "high" if meesho_score >= 4 else "medium"
        return "Meesho", confidence

    return "Unknown", "low"


def _extract_recipient_block(
    lines: list[str],
    header_patterns: tuple[str, ...],
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Extract (customer_name, customer_address, customer_phone) from a recipient section."""
    start_idx = None
    inline_name: Optional[str] = None

    for idx, line in enumerate(lines):
        for pat in header_patterns:
            match = re.match(pat, line, re.IGNORECASE)
            if match:
                start_idx = idx
                remainder = match.group(1).strip() if match.lastindex else ""
                if remainder and not any(k in remainder.lower() for k in _STOP_ADDRESS_KEYWORDS):
                    inline_name = remainder
                break
        if start_idx is not None:
            break

    if start_idx is None:
        return None, None, None

    block_lines: list[str] = []
    if inline_name:
        block_lines.append(inline_name)

    for line in lines[start_idx + 1 : start_idx + 10]:
        low = line.lower()
        if any(stop in low for stop in _STOP_ADDRESS_KEYWORDS):
            break
        block_lines.append(line)

    if not block_lines:
        return None, None, None

    phone: Optional[str] = None
    cleaned_addr_lines: list[str] = []

    for ln in block_lines:
        # Ignore masked phone placeholders like XXXXXX1234
        if "xxxx" not in ln.lower():
            phone_match = _PHONE_RE.search(ln)
            if phone_match and not phone:
                phone = phone_match.group(1)
        # Keep address lines (strip explicit Phone: prefix if standalone)
        if re.fullmatch(r"(?:ph|phone|mob|mobile|tel)[:\s\-]*[\d\s\+\-xX]+", ln, re.IGNORECASE):
            continue
        cleaned_addr_lines.append(ln)

    if not cleaned_addr_lines:
        return None, None, phone

    customer_name = cleaned_addr_lines[0][:200].strip(" ,:-")
    # Sanity check: name shouldn't look like a pincode-only line or label noise
    if not customer_name or _PINCODE_RE.fullmatch(customer_name) or len(customer_name) < 2:
        customer_name = None
        address_lines = cleaned_addr_lines
    else:
        address_lines = cleaned_addr_lines[1:]

    customer_address = ", ".join(address_lines).strip(" ,") if address_lines else None
    if customer_address and len(customer_address) < 5:
        customer_address = None

    return customer_name, customer_address, phone


def _extract_first_match(text: str, patterns: tuple[str, ...]) -> Optional[str]:
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if match:
            val = match.group(1).strip(" :-#")
            if val:
                return val
    return None


def _parse_flipkart_label(lines: list[str], full_text: str, barcode_info: dict) -> dict:
    """Parse Flipkart / Ekart shipping label text conservatively."""
    order_id = _extract_first_match(
        full_text,
        (
            r"\b(OD\d{14,22})\b",
            r"Order\s*(?:ID|Id|No\.?|Number|#)\s*[:\-]?\s*([A-Z0-9\-]{6,32})",
        ),
    ) or barcode_info.get("order_id_candidate")

    awb_number = _extract_first_match(
        full_text,
        (
            r"\b(FMP[PC][A-Z0-9]{6,20})\b",
            r"AWB\s*(?:No\.?|Number|#)?\s*[:\-]?\s*([A-Z0-9\-]{8,30})",
            r"Tracking\s*(?:ID|No\.?|Number)?\s*[:\-]?\s*([A-Z0-9\-]{8,30})",
        ),
    ) or barcode_info.get("awb_candidate")

    customer_name, customer_address, customer_phone = _extract_recipient_block(
        lines,
        (
            r"^(?:Deliver\s*To|Shipping\s*Address|Ship\s*To|Customer\s*Address|Recipient)\s*[:\-]?\s*(.*)$",
        ),
    )

    product_name = _extract_first_match(
        full_text,
        (
            r"(?:Product\s*(?:Name|Title)|Description|Item\s*Name)\s*[:\-]\s*([^\n]{3,200})",
        ),
    )
    sku = _extract_first_match(
        full_text,
        (
            r"\bSKU\s*(?:ID|Code)?\s*[:\-]\s*([A-Za-z0-9_\-\/\.]{2,80})",
        ),
    )
    qty_raw = _extract_first_match(
        full_text,
        (
            r"\b(?:Qty|Quantity)\s*[:\-]?\s*(\d{1,4})\b",
        ),
    )
    price_raw = _extract_first_match(
        full_text,
        (
            r"(?:Total\s*(?:Amount|Price)?|Selling\s*Price|COD\s*(?:Amount)?|Grand\s*Total)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        ),
    )

    return {
        "order_id": order_id,
        "awb_number": awb_number,
        "customer_name": customer_name,
        "customer_address": customer_address,
        "customer_phone": customer_phone,
        "product_name": product_name,
        "sku": sku,
        "quantity": _parse_int(qty_raw),
        "selling_price": _parse_decimal(price_raw),
    }


def _parse_meesho_label(lines: list[str], full_text: str, barcode_info: dict) -> dict:
    """Parse Meesho / Valmo / partner courier shipping label text conservatively."""
    order_id = _extract_first_match(
        full_text,
        (
            r"Sub\s*Order\s*(?:No\.?|Number|ID)?\s*[:\-]?\s*([A-Za-z0-9_\-]{6,32})",
            r"Order\s*(?:ID|No\.?|Number|#)\s*[:\-]?\s*([A-Za-z0-9_\-]{6,32})",
        ),
    ) or barcode_info.get("order_id_candidate")

    awb_number = _extract_first_match(
        full_text,
        (
            r"AWB\s*(?:No\.?|Number|#)?\s*[:\-]?\s*([A-Z0-9\-]{8,30})",
            r"Tracking\s*(?:ID|No\.?|Number)?\s*[:\-]?\s*([A-Z0-9\-]{8,30})",
            r"\b(VL[A-Z0-9]{8,22})\b",
        ),
    ) or barcode_info.get("awb_candidate")

    customer_name, customer_address, customer_phone = _extract_recipient_block(
        lines,
        (
            r"^(?:Customer\s*Address|Ship\s*To|Deliver\s*To|To)\s*[:\-]?\s*(.*)$",
        ),
    )

    product_name = _extract_first_match(
        full_text,
        (
            r"(?:Product\s*(?:Name|Details)?|Item|Description)\s*[:\-]\s*([^\n]{3,200})",
        ),
    )
    sku = _extract_first_match(
        full_text,
        (
            r"\bSKU\s*(?:ID|Code)?\s*[:\-]\s*([A-Za-z0-9_\-\/\.]{2,80})",
        ),
    )
    qty_raw = _extract_first_match(
        full_text,
        (
            r"\b(?:Qty|Quantity)\s*[:\-]?\s*(\d{1,4})\b",
        ),
    )
    price_raw = _extract_first_match(
        full_text,
        (
            r"(?:COD\s*(?:Collectable)?|Total\s*(?:Amount|Price)?|Selling\s*Price|Price)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        ),
    )

    return {
        "order_id": order_id,
        "awb_number": awb_number,
        "customer_name": customer_name,
        "customer_address": customer_address,
        "customer_phone": customer_phone,
        "product_name": product_name,
        "sku": sku,
        "quantity": _parse_int(qty_raw),
        "selling_price": _parse_decimal(price_raw),
    }


def _parse_generic_label(lines: list[str], full_text: str, barcode_info: dict) -> dict:
    """Fallback conservative parser when marketplace could not be identified."""
    order_id = _extract_first_match(
        full_text,
        (
            r"(?:Sub\s*)?Order\s*(?:ID|No\.?|Number|#)\s*[:\-]?\s*([A-Za-z0-9_\-]{6,32})",
        ),
    ) or barcode_info.get("order_id_candidate")

    awb_number = _extract_first_match(
        full_text,
        (
            r"(?:AWB|Tracking)\s*(?:No\.?|Number|ID|#)?\s*[:\-]?\s*([A-Z0-9\-]{8,30})",
        ),
    ) or barcode_info.get("awb_candidate")

    customer_name, customer_address, customer_phone = _extract_recipient_block(
        lines,
        (
            r"^(?:Customer\s*Address|Deliver\s*To|Ship\s*To|Recipient)\s*[:\-]?\s*(.*)$",
        ),
    )

    product_name = _extract_first_match(
        full_text,
        (r"(?:Product\s*(?:Name)?|Description|Item)\s*[:\-]\s*([^\n]{3,200})",),
    )
    sku = _extract_first_match(
        full_text,
        (r"\bSKU\s*(?:ID|Code)?\s*[:\-]\s*([A-Za-z0-9_\-\/\.]{2,80})",),
    )
    qty_raw = _extract_first_match(full_text, (r"\b(?:Qty|Quantity)\s*[:\-]?\s*(\d{1,4})\b",))
    price_raw = _extract_first_match(
        full_text,
        (r"(?:Total|Price|COD)\s*[:\-]?\s*(?:Rs\.?|INR|₹)?\s*([\d,]+(?:\.\d{1,2})?)",),
    )

    return {
        "order_id": order_id,
        "awb_number": awb_number,
        "customer_name": customer_name,
        "customer_address": customer_address,
        "customer_phone": customer_phone,
        "product_name": product_name,
        "sku": sku,
        "quantity": _parse_int(qty_raw),
        "selling_price": _parse_decimal(price_raw),
    }


def parse_shipping_label(
    barcode_data: Optional[str] = None,
    ocr_raw_text: Optional[str] = None,
    hint_platform: Optional[PlatformType] = None,
    is_synthetic_sample: bool = False,
) -> ParsedLabelResponse:
    """Parse barcode + OCR text into structured fields without inventing missing values."""
    cleaned_ocr = _clean_text(ocr_raw_text)
    lines = _non_empty_lines(cleaned_ocr)
    barcode_info = parse_barcode_data(barcode_data)

    platform, confidence = detect_marketplace(cleaned_ocr, barcode_info, hint_platform=hint_platform)

    if platform == "Flipkart":
        fields = _parse_flipkart_label(lines, cleaned_ocr, barcode_info)
    elif platform == "Meesho":
        fields = _parse_meesho_label(lines, cleaned_ocr, barcode_info)
    else:
        fields = _parse_generic_label(lines, cleaned_ocr, barcode_info)

    # Track missing / uncertain fields honestly
    check_fields = (
        ("order_id", "Order ID"),
        ("awb_number", "AWB / Tracking Number"),
        ("customer_name", "Customer Name"),
        ("customer_address", "Customer Address"),
        ("product_name", "Product Name"),
        ("sku", "SKU"),
        ("quantity", "Quantity"),
    )
    missing_fields: list[str] = []
    field_notes: dict[str, str] = {}
    review_reasons: list[str] = []

    if platform == "Unknown":
        missing_fields.append("platform")
        review_reasons.append("Marketplace could not be confirmed automatically; please select Flipkart or Meesho.")
        field_notes["platform"] = "Uncertain"
    elif confidence != "high":
        field_notes["platform"] = f"Detected ({confidence} confidence)"

    for key, label in check_fields:
        if fields.get(key) is None:
            missing_fields.append(key)
            field_notes[key] = "Not detected — leave blank or enter manually"

    if not cleaned_ocr:
        review_reasons.append("No OCR label text provided; barcode alone does not contain customer or item details.")
    elif missing_fields:
        review_reasons.append(f"{len(missing_fields)} field(s) missing or uncertain from label OCR; please review before confirming.")

    # Never mark raw parsed output as Verified automatically
    return ParsedLabelResponse(
        platform=platform,
        platform_confidence=confidence,
        order_id=fields["order_id"],
        awb_number=fields["awb_number"],
        customer_name=fields["customer_name"],
        customer_address=fields["customer_address"],
        customer_phone=fields["customer_phone"],
        product_name=fields["product_name"],
        sku=fields["sku"],
        quantity=fields["quantity"],
        selling_price=fields["selling_price"],
        barcode_data=barcode_info["barcode_data"],
        ocr_raw_text=cleaned_ocr or None,
        verification_status="Needs Review",
        missing_fields=missing_fields,
        review_reasons=review_reasons,
        field_notes=field_notes,
        is_synthetic_sample=is_synthetic_sample,
    )


SYNTHETIC_SAMPLE_LABELS = [
    {
        "id": "synthetic-flipkart-1",
        "title": "Flipkart Sample Label (Synthetic Test Data)",
        "is_synthetic_sample": True,
        "notice": "SYNTHETIC TEST DATA ONLY — Fictional order details for testing scanner & OCR workflow.",
        "barcode_data": "FMPP9876543210",
        "ocr_raw_text": (
            "Ordered Through Flipkart\n"
            "Ekart Logistics - Standard\n"
            "AWB No: FMPP9876543210\n"
            "Order ID: OD431298765432109800\n"
            "Deliver To:\n"
            "Aarav Sharma (SAMPLE)\n"
            "Flat 402, Lotus Residency, MG Road\n"
            "Pune, Maharashtra - 411001\n"
            "Phone: 9876501234\n"
            "Product Name: Cotton Men Polo T-Shirt Navy L\n"
            "SKU: NAMAHA-POLO-NVY-L\n"
            "Qty: 1\n"
            "COD Amount: Rs. 499.00\n"
            "Sold By: NAMAHA Seller Store (Synthetic)"
        ),
    },
    {
        "id": "synthetic-meesho-1",
        "title": "Meesho Sample Label (Synthetic Test Data)",
        "is_synthetic_sample": True,
        "notice": "SYNTHETIC TEST DATA ONLY — Fictional order details for testing scanner & OCR workflow.",
        "barcode_data": "VL998877665544",
        "ocr_raw_text": (
            "Meesho\n"
            "Valmo Express - Prepaid\n"
            "Sub Order No: 583920194827_1\n"
            "AWB Number: VL998877665544\n"
            "Customer Address:\n"
            "Priya Verma (SAMPLE)\n"
            "House 18, Sector 14, Near City Park\n"
            "Jaipur, Rajasthan - 302001\n"
            "Product: Women Printed Kurti Set\n"
            "SKU: KRT-FLR-M-09\n"
            "Qty: 2\n"
            "Total Price: Rs. 798.00\n"
            "Return Address: Warehouse 2, Industrial Area"
        ),
    },
    {
        "id": "synthetic-partial-1",
        "title": "Blurry / Incomplete Label (Tests Needs Review)",
        "is_synthetic_sample": True,
        "notice": "SYNTHETIC TEST DATA ONLY — Intentionally incomplete OCR text to test Needs Review handling.",
        "barcode_data": "881122334455",
        "ocr_raw_text": (
            "Standard Parcel\n"
            "AWB: 881122334455\n"
            "Deliver To:\n"
            "Rohan Patil (SAMPLE)\n"
            "Nashik 422001\n"
            "Qty: 1"
        ),
    },
]
