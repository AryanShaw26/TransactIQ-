"""Vendor and Vendor Invoice entities

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vendors",
        sa.Column("vendor_id", sa.Text(), nullable=False),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("country", sa.CHAR(2), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("onboarding_date", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_vendors_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("vendor_id", "company_id", name="pk_vendors"),
        sa.UniqueConstraint("company_id", "vendor_id", name="uq_vendors_company_vendor"),
    )
    op.create_index("ix_vendors_company_id", "vendors", ["company_id"])

    op.create_table(
        "vendor_invoices",
        sa.Column("invoice_id", sa.Text(), nullable=False),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("vendor_id", sa.Text(), nullable=False),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("occurred_at", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("due_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'submitted'"), nullable=False),
        sa.Column("source_txn_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("total_amount > 0", name="ck_vendor_invoices_total_positive"),
        sa.CheckConstraint(
            "status IN ('draft','submitted','approved','paid','duplicate_submission','rejected')",
            name="ck_vendor_invoices_status",
        ),
        sa.ForeignKeyConstraint(
            ["company_id", "vendor_id"],
            ["vendors.company_id", "vendors.vendor_id"],
            name="fk_vendor_invoices_company_vendor",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("invoice_id", "company_id", name="pk_vendor_invoices"),
        sa.UniqueConstraint("company_id", "invoice_id", name="uq_vendor_invoices_company_invoice"),
        sa.UniqueConstraint(
            "company_id",
            "vendor_id",
            "invoice_number",
            name="uq_vendor_invoices_company_vendor_number",
        ),
    )
    op.create_index(
        "ix_vendor_invoices_company_vendor_occurred",
        "vendor_invoices",
        ["company_id", "vendor_id", sa.text("occurred_at DESC")],
    )

    op.create_table(
        "vendor_invoice_items",
        sa.Column("invoice_item_id", sa.Text(), nullable=False),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("invoice_id", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_vendor_invoice_items_quantity_positive"),
        sa.CheckConstraint("unit_price > 0", name="ck_vendor_invoice_items_unit_price_positive"),
        sa.CheckConstraint("line_total > 0", name="ck_vendor_invoice_items_total_positive"),
        sa.ForeignKeyConstraint(
            ["company_id", "invoice_id"],
            ["vendor_invoices.company_id", "vendor_invoices.invoice_id"],
            name="fk_vendor_invoice_items_company_invoice",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "invoice_item_id",
            "company_id",
            name="pk_vendor_invoice_items",
        ),
        sa.UniqueConstraint(
            "company_id",
            "invoice_id",
            "invoice_item_id",
            name="uq_vendor_invoice_items_company_invoice_item",
        ),
    )
    op.create_index(
        "ix_vendor_invoice_items_company_invoice",
        "vendor_invoice_items",
        ["company_id", "invoice_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_vendor_invoice_items_company_invoice", table_name="vendor_invoice_items")
    op.drop_table("vendor_invoice_items")
    op.drop_index(
        "ix_vendor_invoices_company_vendor_occurred",
        table_name="vendor_invoices",
    )
    op.drop_table("vendor_invoices")
    op.drop_index("ix_vendors_company_id", table_name="vendors")
    op.drop_table("vendors")
