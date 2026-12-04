"""Pydantic schemas for Orders, Scanner OCR parsing, and Reports."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

PlatformType = Literal["Flipkart", "Meesho", "Unknown"]
VerificationStatusType = Literal["Verified", "Needs Review"]


def _clean_optional_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class OrderBase(BaseModel):
    platform: PlatformType = "Unknown"
    order_id: Optional[str] = Field(default=None, max_length=120)
    awb_number: Optional[str] = Field(default=None, max_length=120)
    customer_name: Optional[str] = Field(default=None, max_length=200)
    customer_address: Optional[str] = Field(default=None, max_length=2000)
    customer_phone: Optional[str] = Field(default=None, max_length=32)
    product_name: Optional[str] = Field(default=None, max_length=300)
    sku: Optional[str] = Field(default=None, max_length=120)
    quantity: Optional[int] = Field(default=None, ge=1, le=10000)
    selling_price: Optional[Decimal] = Field(default=None, ge=0, le=9999999)
    barcode_data: Optional[str] = Field(default=None, max_length=2000)
    ocr_raw_text: Optional[str] = Field(default=None, max_length=20000)

    @field_validator(
        "order_id",
        "awb_number",
        "customer_name",
        "customer_address",
        "customer_phone",
        "product_name",
        "sku",
        "barcode_data",
        "ocr_raw_text",
        mode="before",
    )
    @classmethod
    def strip_strings(cls, value: Optional[str]) -> Optional[str]:
        return _clean_optional_str(value)


class OrderCreate(OrderBase):
    confirm_verified: bool = Field(
        default=False,
        description="Must be explicitly true after seller review to mark Verified.",
    )
    scan_date: Optional[datetime] = None


class OrderUpdate(OrderBase):
    verification_status: Optional[VerificationStatusType] = None
    confirm_verified: Optional[bool] = None


class OrderResponse(BaseModel):
    id: int
    platform: str
    order_id: Optional[str]
    awb_number: Optional[str]
    customer_name: Optional[str]
    customer_address: Optional[str]
    customer_phone: Optional[str]
    product_name: Optional[str]
    sku: Optional[str]
    quantity: Optional[int]
    selling_price: Optional[Decimal]
    barcode_data: Optional[str]
    ocr_raw_text: Optional[str]
    scan_date: datetime
    verification_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    items: list[OrderResponse]
    total: int
    page: int
    page_size: int


class DuplicateCheckRequest(BaseModel):
    platform: PlatformType = "Unknown"
    order_id: Optional[str] = Field(default=None, max_length=120)
    awb_number: Optional[str] = Field(default=None, max_length=120)
    exclude_order_db_id: Optional[int] = None


class DuplicateMatchSummary(BaseModel):
    id: int
    platform: str
    order_id: Optional[str]
    awb_number: Optional[str]
    customer_name: Optional[str]
    scan_date: datetime
    verification_status: str
    matched_on: str


class DuplicateCheckResponse(BaseModel):
    is_duplicate: bool
    matches: list[DuplicateMatchSummary] = []


class ParseLabelRequest(BaseModel):
    barcode_data: Optional[str] = Field(default=None, max_length=2000)
    ocr_raw_text: Optional[str] = Field(default=None, max_length=20000)
    hint_platform: Optional[PlatformType] = None


class ParsedLabelResponse(BaseModel):
    platform: PlatformType
    platform_confidence: str
    order_id: Optional[str] = None
    awb_number: Optional[str] = None
    customer_name: Optional[str] = None
    customer_address: Optional[str] = None
    customer_phone: Optional[str] = None
    product_name: Optional[str] = None
    sku: Optional[str] = None
    quantity: Optional[int] = None
    selling_price: Optional[Decimal] = None
    barcode_data: Optional[str] = None
    ocr_raw_text: Optional[str] = None
    verification_status: VerificationStatusType = "Needs Review"
    missing_fields: list[str] = []
    review_reasons: list[str] = []
    field_notes: dict[str, str] = {}
    is_synthetic_sample: bool = False
