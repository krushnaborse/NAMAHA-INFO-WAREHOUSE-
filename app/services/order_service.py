"""Order CRUD, duplicate detection, timezone-aware filtering, and reporting aggregations."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.order import Order
from app.schemas.order import (
    DuplicateMatchSummary,
    OrderCreate,
    OrderUpdate,
)


def _get_tz() -> ZoneInfo:
    settings = get_settings()
    try:
        return ZoneInfo(settings.app_timezone)
    except Exception:
        return ZoneInfo("UTC")


def local_date_bounds_utc(start_d: date, end_d: date) -> tuple[datetime, datetime]:
    """Convert inclusive local calendar dates to [start_utc, end_utc) bounds."""
    tz = _get_tz()
    start_local = datetime.combine(start_d, time.min, tzinfo=tz)
    end_local = datetime.combine(end_d + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def today_local_date() -> date:
    return datetime.now(_get_tz()).date()


def find_duplicate_orders(
    db: Session,
    seller_id: int,
    platform: str,
    order_id: Optional[str],
    awb_number: Optional[str],
    exclude_order_db_id: Optional[int] = None,
) -> list[DuplicateMatchSummary]:
    """Find existing orders matching the same AWB or marketplace-specific Order ID."""
    clean_awb = awb_number.strip() if awb_number and awb_number.strip() else None
    clean_order_id = order_id.strip() if order_id and order_id.strip() else None

    conditions = []
    if clean_awb:
        conditions.append(func.lower(Order.awb_number) == clean_awb.lower())
    if clean_order_id:
        conditions.append(
            (Order.platform == platform) & (func.lower(Order.order_id) == clean_order_id.lower())
        )

    if not conditions:
        return []

    stmt = select(Order).where(Order.seller_id == seller_id, or_(*conditions))
    if exclude_order_db_id is not None:
        stmt = stmt.where(Order.id != exclude_order_db_id)

    rows = db.scalars(stmt).all()
    matches: list[DuplicateMatchSummary] = []
    for row in rows:
        matched_parts = []
        if clean_awb and row.awb_number and row.awb_number.lower() == clean_awb.lower():
            matched_parts.append("AWB Number")
        if (
            clean_order_id
            and row.order_id
            and row.platform == platform
            and row.order_id.lower() == clean_order_id.lower()
        ):
            matched_parts.append(f"{platform} Order ID")

        matches.append(
            DuplicateMatchSummary(
                id=row.id,
                platform=row.platform,
                order_id=row.order_id,
                awb_number=row.awb_number,
                customer_name=row.customer_name,
                scan_date=row.scan_date,
                verification_status=row.verification_status,
                matched_on=" & ".join(matched_parts) if matched_parts else "Tracking Reference",
            )
        )
    return matches


def _determine_verification_status(
    platform: str,
    order_id: Optional[str],
    awb_number: Optional[str],
    confirm_verified: bool,
) -> str:
    """Never mark unverified or incomplete-identity orders as Verified."""
    if not confirm_verified:
        return "Needs Review"
    if platform not in ("Flipkart", "Meesho"):
        return "Needs Review"
    if not order_id and not awb_number:
        return "Needs Review"
    return "Verified"


def create_order(db: Session, seller_id: int, payload: OrderCreate) -> Order:
    """Create a new order after enforcing duplicate checks and verification rules."""
    matches = find_duplicate_orders(
        db=db,
        seller_id=seller_id,
        platform=payload.platform,
        order_id=payload.order_id,
        awb_number=payload.awb_number,
    )
    if matches:
        first = matches[0]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"Duplicate order detected ({first.matched_on} already exists in order #{first.id}).",
                "matches": [m.model_dump(mode="json") for m in matches],
            },
        )

    verification_status = _determine_verification_status(
        platform=payload.platform,
        order_id=payload.order_id,
        awb_number=payload.awb_number,
        confirm_verified=payload.confirm_verified,
    )

    order = Order(
        seller_id=seller_id,
        platform=payload.platform,
        order_id=payload.order_id,
        awb_number=payload.awb_number,
        customer_name=payload.customer_name,
        customer_address=payload.customer_address,
        customer_phone=payload.customer_phone,
        product_name=payload.product_name,
        sku=payload.sku,
        quantity=payload.quantity,
        selling_price=payload.selling_price,
        barcode_data=payload.barcode_data,
        ocr_raw_text=payload.ocr_raw_text,
        scan_date=payload.scan_date or datetime.now(timezone.utc),
        verification_status=verification_status,
    )
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Duplicate order detected by database constraint.", "matches": []},
        )
    db.refresh(order)
    return order


def get_order_for_seller(db: Session, seller_id: int, order_db_id: int) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_db_id, Order.seller_id == seller_id))
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return order


def update_order(db: Session, seller_id: int, order_db_id: int, payload: OrderUpdate) -> Order:
    """Update an existing order with duplicate checking."""
    order = get_order_for_seller(db, seller_id, order_db_id)

    matches = find_duplicate_orders(
        db=db,
        seller_id=seller_id,
        platform=payload.platform,
        order_id=payload.order_id,
        awb_number=payload.awb_number,
        exclude_order_db_id=order.id,
    )
    if matches:
        first = matches[0]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"Duplicate conflict with existing order #{first.id} ({first.matched_on}).",
                "matches": [m.model_dump(mode="json") for m in matches],
            },
        )

    order.platform = payload.platform
    order.order_id = payload.order_id
    order.awb_number = payload.awb_number
    order.customer_name = payload.customer_name
    order.customer_address = payload.customer_address
    order.customer_phone = payload.customer_phone
    order.product_name = payload.product_name
    order.sku = payload.sku
    order.quantity = payload.quantity
    order.selling_price = payload.selling_price
    if payload.barcode_data is not None:
        order.barcode_data = payload.barcode_data
    if payload.ocr_raw_text is not None:
        order.ocr_raw_text = payload.ocr_raw_text

    if payload.confirm_verified is not None:
        order.verification_status = _determine_verification_status(
            platform=order.platform,
            order_id=order.order_id,
            awb_number=order.awb_number,
            confirm_verified=payload.confirm_verified,
        )
    elif payload.verification_status is not None:
        order.verification_status = _determine_verification_status(
            platform=order.platform,
            order_id=order.order_id,
            awb_number=order.awb_number,
            confirm_verified=(payload.verification_status == "Verified"),
        )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"message": "Duplicate order conflict on update.", "matches": []},
        )
    db.refresh(order)
    return order


def delete_order(db: Session, seller_id: int, order_db_id: int) -> None:
    order = get_order_for_seller(db, seller_id, order_db_id)
    db.delete(order)
    db.commit()


def query_orders(
    db: Session,
    seller_id: int,
    search: Optional[str] = None,
    platform: Optional[str] = None,
    verification_status: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[Order], int]:
    """Filter and paginate orders for a seller."""
    stmt = select(Order).where(Order.seller_id == seller_id)

    if platform and platform != "all":
        stmt = stmt.where(Order.platform == platform)
    if verification_status and verification_status != "all":
        stmt = stmt.where(Order.verification_status == verification_status)
    if start_date and end_date:
        start_utc, end_utc = local_date_bounds_utc(start_date, end_date)
        stmt = stmt.where(Order.scan_date >= start_utc, Order.scan_date < end_utc)
    elif start_date:
        start_utc, _ = local_date_bounds_utc(start_date, start_date)
        stmt = stmt.where(Order.scan_date >= start_utc)
    elif end_date:
        _, end_utc = local_date_bounds_utc(end_date, end_date)
        stmt = stmt.where(Order.scan_date < end_utc)

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Order.awb_number.ilike(term),
                Order.order_id.ilike(term),
                Order.customer_name.ilike(term),
                Order.sku.ilike(term),
                Order.product_name.ilike(term),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0

    stmt = stmt.order_by(Order.scan_date.desc(), Order.id.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = list(db.scalars(stmt).all())
    return items, total


def get_dashboard_summary(db: Session, seller_id: int) -> dict:
    """Compute dashboard statistics, 7-day trend, and recent orders."""
    today = today_local_date()
    today_start, today_end = local_date_bounds_utc(today, today)

    total_orders = db.scalar(select(func.count(Order.id)).where(Order.seller_id == seller_id)) or 0
    todays_orders = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.seller_id == seller_id,
                Order.scan_date >= today_start,
                Order.scan_date < today_end,
            )
        )
        or 0
    )
    flipkart_orders = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.seller_id == seller_id,
                Order.platform == "Flipkart",
            )
        )
        or 0
    )
    meesho_orders = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.seller_id == seller_id,
                Order.platform == "Meesho",
            )
        )
        or 0
    )
    needs_review_orders = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.seller_id == seller_id,
                Order.verification_status == "Needs Review",
            )
        )
        or 0
    )

    recent_orders = list(
        db.scalars(
            select(Order)
            .where(Order.seller_id == seller_id)
            .order_by(Order.scan_date.desc(), Order.id.desc())
            .limit(8)
        ).all()
    )

    # 7-day daily breakdown for chart
    trend_start = today - timedelta(days=6)
    trend_start_utc, trend_end_utc = local_date_bounds_utc(trend_start, today)
    trend_rows = db.scalars(
        select(Order).where(
            Order.seller_id == seller_id,
            Order.scan_date >= trend_start_utc,
            Order.scan_date < trend_end_utc,
        )
    ).all()

    tz = _get_tz()
    daily_map: dict[str, dict[str, int]] = {}
    for offset in range(7):
        d = trend_start + timedelta(days=offset)
        daily_map[d.isoformat()] = {"Flipkart": 0, "Meesho": 0, "Unknown": 0, "total": 0}

    for row in trend_rows:
        dt = row.scan_date
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        d_key = dt.astimezone(tz).date().isoformat()
        if d_key in daily_map:
            plat = row.platform if row.platform in ("Flipkart", "Meesho") else "Unknown"
            daily_map[d_key][plat] += 1
            daily_map[d_key]["total"] += 1

    daily_trend = [{"date": k, **v} for k, v in daily_map.items()]

    return {
        "total_orders": total_orders,
        "todays_orders": todays_orders,
        "flipkart_orders": flipkart_orders,
        "meesho_orders": meesho_orders,
        "needs_review_orders": needs_review_orders,
        "verified_orders": max(0, total_orders - needs_review_orders),
        "unknown_orders": max(0, total_orders - flipkart_orders - meesho_orders),
        "daily_trend": daily_trend,
        "recent_orders": recent_orders,
    }


def get_reports_summary(
    db: Session,
    seller_id: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict:
    """Aggregate daily, monthly, platform, and verification metrics for Reports."""
    today = today_local_date()
    if start_date is None:
        start_date = today - timedelta(days=29)
    if end_date is None:
        end_date = today
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    start_utc, end_utc = local_date_bounds_utc(start_date, end_date)
    orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.seller_id == seller_id,
                Order.scan_date >= start_utc,
                Order.scan_date < end_utc,
            )
            .order_by(Order.scan_date.asc())
        ).all()
    )

    tz = _get_tz()
    daily_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"Flipkart": 0, "Meesho": 0, "Unknown": 0, "needs_review": 0, "total": 0}
    )
    monthly_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"Flipkart": 0, "Meesho": 0, "Unknown": 0, "needs_review": 0, "total": 0}
    )
    platform_totals = {"Flipkart": 0, "Meesho": 0, "Unknown": 0}
    needs_review_count = 0

    for row in orders:
        dt = row.scan_date
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_dt = dt.astimezone(tz)
        d_key = local_dt.date().isoformat()
        m_key = local_dt.strftime("%Y-%m")
        plat = row.platform if row.platform in ("Flipkart", "Meesho") else "Unknown"

        daily_counts[d_key][plat] += 1
        daily_counts[d_key]["total"] += 1
        monthly_counts[m_key][plat] += 1
        monthly_counts[m_key]["total"] += 1
        platform_totals[plat] += 1

        if row.verification_status == "Needs Review":
            daily_counts[d_key]["needs_review"] += 1
            monthly_counts[m_key]["needs_review"] += 1
            needs_review_count += 1

    daily_series = [{"date": k, **daily_counts[k]} for k in sorted(daily_counts.keys())]
    monthly_series = [{"month": k, **monthly_counts[k]} for k in sorted(monthly_counts.keys())]

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_orders": len(orders),
        "flipkart_orders": platform_totals["Flipkart"],
        "meesho_orders": platform_totals["Meesho"],
        "unknown_orders": platform_totals["Unknown"],
        "needs_review_orders": needs_review_count,
        "verified_orders": len(orders) - needs_review_count,
        "daily_counts": daily_series,
        "monthly_counts": monthly_series,
    }
