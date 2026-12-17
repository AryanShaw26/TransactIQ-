import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import REAL, CheckConstraint, ForeignKey, Index, Numeric, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint("company_id ~ '^[a-z0-9-]{3,40}$'", name="slug"),
        CheckConstraint("char_length(name) BETWEEN 2 AND 120", name="name"),
    )

    company_id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("company_id", "name", name="uq_departments_company_name"),
        UniqueConstraint("company_id", "department_id", name="uq_departments_company_id"),
        Index("ix_departments_company_id", "company_id"),
    )

    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    company_id: Mapped[str] = mapped_column(
        Text, ForeignKey("companies.company_id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)


class CompanyLicense(Base):
    __tablename__ = "company_licenses"
    __table_args__ = (
        CheckConstraint("status IN ('active','revoked','expired')", name="status"),
        Index("ix_company_licenses_company_id", "company_id"),
    )

    license_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    company_id: Mapped[str] = mapped_column(
        Text, ForeignKey("companies.company_id", ondelete="CASCADE"), nullable=False
    )
    plan_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    issued_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    revocation_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class CompanySettings(Base):
    __tablename__ = "company_settings"
    __table_args__ = (
        CheckConstraint("approval_limit > 0", name="limit"),
        CheckConstraint(
            "review_threshold > 0 AND review_threshold < block_threshold AND block_threshold <= 1",
            name="thresholds",
        ),
    )

    company_id: Mapped[str] = mapped_column(
        Text, ForeignKey("companies.company_id", ondelete="CASCADE"), primary_key=True
    )
    approval_limit: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, server_default=text("10000.00")
    )
    review_threshold: Mapped[float] = mapped_column(REAL, nullable=False, server_default=text("0.45"))
    block_threshold: Mapped[float] = mapped_column(REAL, nullable=False, server_default=text("0.80"))
    timezone: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'Asia/Kolkata'"))
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
