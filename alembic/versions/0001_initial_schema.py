"""Initial users and orders schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-04
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=False),
        sa.Column("store_name", sa.String(length=160), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("seller_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("order_id", sa.String(length=120), nullable=True),
        sa.Column("awb_number", sa.String(length=120), nullable=True),
        sa.Column("customer_name", sa.String(length=200), nullable=True),
        sa.Column("customer_address", sa.Text(), nullable=True),
        sa.Column("customer_phone", sa.String(length=32), nullable=True),
        sa.Column("product_name", sa.String(length=300), nullable=True),
        sa.Column("sku", sa.String(length=120), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("selling_price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("barcode_data", sa.Text(), nullable=True),
        sa.Column("ocr_raw_text", sa.Text(), nullable=True),
        sa.Column("scan_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("seller_id", "awb_number", name="uq_orders_seller_awb"),
        sa.UniqueConstraint("seller_id", "platform", "order_id", name="uq_orders_seller_platform_order_id"),
    )
    op.create_index("ix_orders_seller_id", "orders", ["seller_id"], unique=False)
    op.create_index("ix_orders_platform", "orders", ["platform"], unique=False)
    op.create_index("ix_orders_order_id", "orders", ["order_id"], unique=False)
    op.create_index("ix_orders_awb_number", "orders", ["awb_number"], unique=False)
    op.create_index("ix_orders_scan_date", "orders", ["scan_date"], unique=False)
    op.create_index("ix_orders_verification_status", "orders", ["verification_status"], unique=False)
    op.create_index("ix_orders_seller_scan_date", "orders", ["seller_id", "scan_date"], unique=False)
    op.create_index("ix_orders_seller_platform", "orders", ["seller_id", "platform"], unique=False)
    op.create_index("ix_orders_seller_status", "orders", ["seller_id", "verification_status"], unique=False)


def downgrade() -> None:
    op.drop_table("orders")
    op.drop_table("users")
