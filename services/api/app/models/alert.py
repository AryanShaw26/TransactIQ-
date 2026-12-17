import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("txn_id", name="uq_alerts_txn"),
        ForeignKeyConstraint(
            ["company_id", "txn_id"],
            ["transactions.company_id", "transactions.txn_id"],
            ondelete="CASCADE",
            name="fk_alerts_company_txn",
        ),
        CheckConstraint("severity IN ('MEDIUM','HIGH')", name="severity"),
        CheckConstraint("status IN ('OPEN','CONFIRMED_FRAUD','FALSE_POSITIVE')", name="status"),
        CheckConstraint(
            "(status = 'OPEN' AND resolved_at IS NULL) OR (status <> 'OPEN' AND resolved_at IS NOT NULL)",
            name="resolution",
        ),
        CheckConstraint("note IS NULL OR char_length(note) <= 2000", name="note"),
        Index("ix_alerts_company_status_created", "company_id", "status", text("created_at DESC")),
    )

    alert_id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    company_id: Mapped[str] = mapped_column(Text, nullable=False)
    txn_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'OPEN'"))
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
