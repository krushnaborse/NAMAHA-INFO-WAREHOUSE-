"""Excel (.xlsx) export endpoint."""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.services import excel_service, order_service
from app.services.security import get_current_user

router = APIRouter(prefix="/api/export", tags=["Excel Export"])


@router.get("/excel")
def export_orders_excel(
    scope: Literal["all", "today", "range"] = Query(default="all"),
    platform: Literal["all", "Flipkart", "Meesho"] = Query(default="all"),
    verification_status: Literal["all", "Verified", "Needs Review"] = Query(default="all"),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Export matching seller orders into a formatted OpenPyXL .xlsx workbook."""
    today = order_service.today_local_date()
    effective_start = start_date
    effective_end = end_date

    if scope == "today":
        effective_start = today
        effective_end = today
    elif scope == "range":
        if not effective_start and not effective_end:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please provide a start date or end date for custom date range export.",
            )
        if effective_start and effective_end and effective_start > effective_end:
            effective_start, effective_end = effective_end, effective_start
    else:
        effective_start = None
        effective_end = None

    try:
        orders, _ = order_service.query_orders(
            db=db,
            seller_id=current_user.id,
            search=search,
            platform=platform,
            verification_status=verification_status,
            start_date=effective_start,
            end_date=effective_end,
            page=1,
            page_size=50000,
        )
        xlsx_bytes = excel_service.generate_orders_workbook_bytes(orders)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate Excel export file. Please try again.",
        ) from exc

    plat_slug = platform.lower() if platform != "all" else "all-platforms"
    filename = f"namaha-orders-{scope}-{plat_slug}-{today.isoformat()}.xlsx"

    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
