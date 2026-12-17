"""companies, departments, company_licenses, and company_settings

Revision ID: 0001
Revises:
Create Date: 2026-12-17 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("company_id ~ '^[a-z0-9-]{3,40}$'", name="ck_companies_slug"),
        sa.CheckConstraint("char_length(name) BETWEEN 2 AND 120", name="ck_companies_name"),
        sa.PrimaryKeyConstraint("company_id", name="pk_companies"),
    )

    op.create_table(
        "departments",
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_departments_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("department_id", name="pk_departments"),
        sa.UniqueConstraint("company_id", "name", name="uq_departments_company_name"),
        sa.UniqueConstraint("company_id", "department_id", name="uq_departments_company_id"),
    )
    op.create_index("ix_departments_company_id", "departments", ["company_id"])

    op.create_table(
        "company_licenses",
        sa.Column(
            "license_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("plan_name", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "issued_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("expires_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("revoked_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revocation_note", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('active','revoked','expired')", name="ck_company_licenses_status"),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_company_licenses_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("license_id", name="pk_company_licenses"),
    )
    op.create_index("ix_company_licenses_company_id", "company_licenses", ["company_id"])

    op.create_table(
        "company_settings",
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("approval_limit", sa.Numeric(14, 2), server_default=sa.text("10000.00"), nullable=False),
        sa.Column("review_threshold", sa.REAL(), server_default=sa.text("0.45"), nullable=False),
        sa.Column("block_threshold", sa.REAL(), server_default=sa.text("0.80"), nullable=False),
        sa.Column("timezone", sa.Text(), server_default=sa.text("'Asia/Kolkata'"), nullable=False),
        sa.Column(
            "updated_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("approval_limit > 0", name="ck_company_settings_limit"),
        sa.CheckConstraint(
            "review_threshold > 0 AND review_threshold < block_threshold AND block_threshold <= 1",
            name="ck_company_settings_thresholds",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_company_settings_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("company_id", name="pk_company_settings"),
    )


def downgrade() -> None:
    op.drop_table("company_settings")
    op.drop_index("ix_company_licenses_company_id", table_name="company_licenses")
    op.drop_table("company_licenses")
    op.drop_index("ix_departments_company_id", table_name="departments")
    op.drop_table("departments")
    op.drop_table("companies")
