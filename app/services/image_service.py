"""Image upload validation and basic quality diagnostics (no disk persistence of customer labels)."""

from io import BytesIO

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageStat, UnidentifiedImageError

from app.config import get_settings

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}


async def validate_label_image(file: UploadFile) -> dict:
    """
    Validate uploaded label image type, size, dimensions, and contrast/blur heuristic.
    Processes image entirely in memory so no customer shipping label is saved to disk.
    """
    settings = get_settings()

    content_type = (file.content_type or "").lower()
    if content_type and content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Please upload a JPEG, PNG, or WebP image.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )

    if len(raw_bytes) > settings.max_image_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.max_image_upload_mb} MB.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            if img.format not in ALLOWED_PIL_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid image type. Only JPEG, PNG, and WebP images are allowed.",
                )
            width, height = img.size
            gray = img.convert("L")
            stat = ImageStat.Stat(gray)
            stddev = stat.stddev[0] if stat.stddev else 0.0
            mean_brightness = stat.mean[0] if stat.mean else 0.0
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Corrupted or unreadable image file.",
        )

    warnings: list[str] = []
    quality = "good"

    if width < 400 or height < 300:
        quality = "poor"
        warnings.append("Image resolution is low; move closer to the shipping label for clearer OCR.")
    if stddev < 18:
        quality = "poor"
        warnings.append("Image contrast is very low or blurry; improve lighting and hold steady.")
    if mean_brightness < 45:
        quality = "poor"
        warnings.append("Image appears too dark; turn on the flashlight or move to brighter lighting.")
    elif mean_brightness > 240:
        quality = "poor"
        warnings.append("Image appears overexposed; avoid direct glare on thermal label paper.")

    return {
        "valid": True,
        "width": width,
        "height": height,
        "size_bytes": len(raw_bytes),
        "quality": quality,
        "warnings": warnings,
    }
