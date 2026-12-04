"""Dashboard and reports aggregation API endpoints."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.order import OrderResponse
from app.services import order_service
from app.services.security import get_current_user

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/dashboard")
def dashboard_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return dashboard KPIs, 7-day trend, and recent scanned orders."""
    data = order_service.get_dashboard_summary(db=db, seller_id=current_user.id)
    data["recent_orders"] = [
        OrderResponse.model_validate(item).model_dump(mode="json") for item in data["recent_orders"]
    ]
    return data


@router.get("/summary")
def reports_summary(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return daily, monthly, platform, and review-status metrics."""
    return order_service.get_reports_summary(
        db=db,
        seller_id=current_user.id,
        start_date=start_date,
        end_date=end_date,
    )
