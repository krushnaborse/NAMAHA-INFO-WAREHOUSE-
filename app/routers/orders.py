"""Order management CRUD and duplicate detection endpoints."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.order import (
    DuplicateCheckRequest,
    DuplicateCheckResponse,
    OrderCreate,
    OrderListResponse,
    OrderResponse,
    OrderUpdate,
)
from app.services import order_service
from app.services.security import get_current_user

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.get("", response_model=OrderListResponse)
def list_orders(
    search: Optional[str] = Query(default=None, max_length=120),
    platform: Optional[str] = Query(default=None, max_length=32),
    verification_status: Optional[str] = Query(default=None, max_length=32),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List and filter orders for the authenticated seller."""
    items, total = order_service.query_orders(
        db=db,
        seller_id=current_user.id,
        search=search,
        platform=platform,
        verification_status=verification_status,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    return OrderListResponse(
        items=[OrderResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/check-duplicate", response_model=DuplicateCheckResponse)
def check_duplicate(
    payload: DuplicateCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Check whether an AWB number or marketplace Order ID already exists."""
    matches = order_service.find_duplicate_orders(
        db=db,
        seller_id=current_user.id,
        platform=payload.platform,
        order_id=payload.order_id,
        awb_number=payload.awb_number,
        exclude_order_db_id=payload.exclude_order_db_id,
    )
    return DuplicateCheckResponse(is_duplicate=len(matches) > 0, matches=matches)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Save a verified or needs-review order after duplicate checks."""
    return order_service.create_order(db=db, seller_id=current_user.id, payload=payload)


@router.get("/{order_db_id}", response_model=OrderResponse)
def get_order(
    order_db_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get details of a single order."""
    return order_service.get_order_for_seller(db=db, seller_id=current_user.id, order_db_id=order_db_id)


@router.put("/{order_db_id}", response_model=OrderResponse)
def update_order(
    order_db_id: int,
    payload: OrderUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update order fields or verification status."""
    return order_service.update_order(
        db=db, seller_id=current_user.id, order_db_id=order_db_id, payload=payload
    )


@router.delete("/{order_db_id}")
def delete_order(
    order_db_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an order belonging to the authenticated seller."""
    order_service.delete_order(db=db, seller_id=current_user.id, order_db_id=order_db_id)
    return {"message": "Order deleted successfully."}
