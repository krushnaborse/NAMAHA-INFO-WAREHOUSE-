"""Barcode & shipping label OCR parsing, image validation, and synthetic test mode endpoints."""

from fastapi import APIRouter, Depends, File, UploadFile

from app.models.user import User
from app.schemas.order import ParseLabelRequest, ParsedLabelResponse
from app.services.image_service import validate_label_image
from app.services.label_parser import SYNTHETIC_SAMPLE_LABELS, parse_shipping_label
from app.services.security import get_current_user

router = APIRouter(prefix="/api/scanner", tags=["Scanner & OCR"])


@router.post("/parse-label", response_model=ParsedLabelResponse)
def parse_label(
    payload: ParseLabelRequest,
    _current_user: User = Depends(get_current_user),
):
    """Parse barcode + OCR raw text into preview fields without inventing missing data."""
    return parse_shipping_label(
        barcode_data=payload.barcode_data,
        ocr_raw_text=payload.ocr_raw_text,
        hint_platform=payload.hint_platform,
    )


@router.post("/validate-image")
async def validate_image(
    file: UploadFile = File(...),
    _current_user: User = Depends(get_current_user),
):
    """Validate uploaded label image file type, size, and quality diagnostics."""
    return await validate_label_image(file)


@router.get("/samples")
def get_synthetic_samples(_current_user: User = Depends(get_current_user)):
    """Return clearly labeled synthetic sample labels for test mode."""
    return {"samples": SYNTHETIC_SAMPLE_LABELS}
