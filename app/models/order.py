"""Order model with indexes and duplicate protection."""

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Order(Base):
    """Scanned and verified/pending marketplace shipping order."""

    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("seller_id", "awb_number", name="uq_orders_seller_awb"),
        UniqueConstraint("seller_id", "platform", "order_id", name="uq_orders_seller_platform_order_id"),
        Index("ix_orders_seller_scan_date", "seller_id", "scan_date"),
        Index("ix_orders_seller_platform", "seller_id", "platform"),
        Index("ix_orders_seller_status", "seller_id", "verification_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    platform: Mapped[str] = mapped_column(String(32), nullable=False, default="Unknown", index=True)
    order_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    awb_number: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)

    customer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    customer_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)

    product_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    barcode_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    scan_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Needs Review", index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    seller = relationship("User", back_populates="orders")
