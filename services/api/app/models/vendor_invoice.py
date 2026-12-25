import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Vendor(Base):
    __tablename__ = "vendors"
    __table_args__ = (
        UniqueConstraint("company_id", "vendor_id", name="uq_vendors_company_vendor"),
        Index("ix_vendors_company_id", "company_id"),
    )

    vendor_id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[str] = mapped_column(
        Text,
        ForeignKey("companies.company_id", ondelete="CASCADE"),
        nullable=False,
        primary_key=True,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    country: Mapped[str | None] = mapped_column(CHAR(2), nullable=True)
    category: Mapped[str | None] = mapped_column(Text, nullable=True)
    onboarding_date: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class VendorInvoice(Base):
    __tablename__ = "vendor_invoices"
    __table_args__ = (
        UniqueConstraint("company_id", "invoice_id", name="uq_vendor_invoices_company_invoice"),
        UniqueConstraint(
            "company_id",
            "vendor_id",
            "invoice_number",
            name="uq_vendor_invoices_company_vendor_number",
        ),
        ForeignKeyConstraint(
            ["company_id", "vendor_id"],
            ["vendors.company_id", "vendors.vendor_id"],
            ondelete="CASCADE",
            name="fk_vendor_invoices_company_vendor",
        ),
        CheckConstraint("total_amount > 0", name="vendor_invoice_total_positive"),
        CheckConstraint("status IN ('draft','submitted','approved','paid','duplicate_submission','rejected')", name="vendor_invoice_status"),
        Index(
            "ix_vendor_invoices_company_vendor_occurred",
            "company_id",
            "vendor_id",
            text("occurred_at DESC"),
        ),
    )

    invoice_id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        primary_key=True,
    )
    vendor_id: Mapped[str] = mapped_column(Text, nullable=False)
    invoice_number: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'submitted'"),
    )
    source_txn_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class VendorInvoiceItem(Base):
    __tablename__ = "vendor_invoice_items"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "invoice_id",
            "invoice_item_id",
            name="uq_vendor_invoice_items_company_invoice_item",
        ),
        ForeignKeyConstraint(
            ["company_id", "invoice_id"],
            ["vendor_invoices.company_id", "vendor_invoices.invoice_id"],
            ondelete="CASCADE",
            name="fk_vendor_invoice_items_company_invoice",
        ),
        CheckConstraint("quantity > 0", name="vendor_invoice_item_quantity_positive"),
        CheckConstraint("unit_price > 0", name="vendor_invoice_item_unit_price_positive"),
        CheckConstraint("line_total > 0", name="vendor_invoice_item_total_positive"),
        Index("ix_vendor_invoice_items_company_invoice", "company_id", "invoice_id"),
    )

    invoice_item_id: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        primary_key=True,
    )
    invoice_id: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
