import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    REAL,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("company_id", "txn_id", name="uq_transactions_company_txn"),
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("channel IN ('card','invoice','reimbursement','payroll')", name="channel"),
        CheckConstraint("decision IS NULL OR decision IN ('APPROVE','REVIEW','BLOCK')", name="decision"),
        CheckConstraint(
            "(risk_score IS NULL OR risk_score BETWEEN 0 AND 1) AND "
            "(rule_score IS NULL OR rule_score BETWEEN 0 AND 1) AND "
            "(ml_score IS NULL OR ml_score BETWEEN 0 AND 1) AND "
            "(shadow_score IS NULL OR shadow_score BETWEEN 0 AND 1)",
            name="scores",
        ),
        Index("ix_transactions_company_occurred", "company_id", text("occurred_at DESC")),
        Index(
            "ix_transactions_company_scored_keyset", "company_id", text("scored_at DESC"), text("txn_id DESC")
        ),
        Index(
            "ix_transactions_flagged",
            "company_id",
            text("scored_at DESC"),
            postgresql_where=text("decision <> 'APPROVE'"),
        ),
    )

    txn_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    company_id: Mapped[str] = mapped_column(
        Text, ForeignKey("companies.company_id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[str] = mapped_column(Text, nullable=False)
    vendor_id: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default=text("'INR'"))
    country: Mapped[str] = mapped_column(CHAR(2), nullable=False, server_default=text("'IN'"))
    channel: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'card'"))
    invoice_no: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    approver_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    vendor_gstin: Mapped[str | None] = mapped_column(String(15), nullable=True)
    vendor_account_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    receipt_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ingested_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    risk_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    rule_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    ml_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    decision: Mapped[str | None] = mapped_column(Text, nullable=True)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    model_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    scored_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    shadow_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
