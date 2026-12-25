"""Durable Vendor Invoice replay marker

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vendor_history_processed",
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("txn_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column(
            "processed_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "pre_event_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_vendor_history_processed_company",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("company_id", "txn_id", name="pk_vendor_history_processed"),
        sa.CheckConstraint(
            "domain IN ('vendor_invoice')",
            name="ck_vendor_history_processed_domain",
        ),
    )
    op.create_index(
        "ix_vendor_history_processed_company_txn",
        "vendor_history_processed",
        ["company_id", "txn_id"],
    )

    op.create_index(
        "uq_vendor_invoices_company_source_txn",
        "vendor_invoices",
        ["company_id", "source_txn_id"],
        unique=True,
        postgresql_where=sa.text("source_txn_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_vendor_invoices_company_source_txn",
        table_name="vendor_invoices",
    )
    op.drop_index(
        "ix_vendor_history_processed_company_txn",
        table_name="vendor_history_processed",
    )
    op.drop_table("vendor_history_processed")
