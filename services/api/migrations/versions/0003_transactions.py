"""transactions table

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17 00:02:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transactions",
        sa.Column("txn_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("employee_id", sa.Text(), nullable=False),
        sa.Column("vendor_id", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.CHAR(3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("country", sa.CHAR(2), server_default=sa.text("'IN'"), nullable=False),
        sa.Column("channel", sa.Text(), server_default=sa.text("'card'"), nullable=False),
        sa.Column("invoice_no", sa.Text(), nullable=True),
        sa.Column("occurred_at", postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("approver_id", sa.Text(), nullable=True),
        sa.Column("vendor_gstin", sa.String(15), nullable=True),
        sa.Column("vendor_account_hash", sa.Text(), nullable=True),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ingested_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("risk_score", sa.REAL(), nullable=True),
        sa.Column("rule_score", sa.REAL(), nullable=True),
        sa.Column("ml_score", sa.REAL(), nullable=True),
        sa.Column("decision", sa.Text(), nullable=True),
        sa.Column(
            "reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("model_version", sa.Text(), nullable=True),
        sa.Column("scored_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("score_revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("shadow_score", sa.REAL(), nullable=True),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("amount > 0", name="ck_transactions_amount"),
        sa.CheckConstraint(
            "channel IN ('card','invoice','reimbursement','payroll')", name="ck_transactions_channel"
        ),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('APPROVE','REVIEW','BLOCK')", name="ck_transactions_decision"
        ),
        sa.CheckConstraint(
            "(risk_score IS NULL OR risk_score BETWEEN 0 AND 1) AND "
            "(rule_score IS NULL OR rule_score BETWEEN 0 AND 1) AND "
            "(ml_score IS NULL OR ml_score BETWEEN 0 AND 1) AND "
            "(shadow_score IS NULL OR shadow_score BETWEEN 0 AND 1)",
            name="ck_transactions_scores",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.company_id"],
            name="fk_transactions_company_id_companies",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("txn_id", name="pk_transactions"),
        sa.UniqueConstraint("company_id", "txn_id", name="uq_transactions_company_txn"),
    )
    op.create_index(
        "ix_transactions_company_occurred", "transactions", ["company_id", sa.text("occurred_at DESC")]
    )
    op.create_index(
        "ix_transactions_company_scored_keyset",
        "transactions",
        ["company_id", sa.text("scored_at DESC"), sa.text("txn_id DESC")],
    )
    op.create_index(
        "ix_transactions_flagged",
        "transactions",
        ["company_id", sa.text("scored_at DESC")],
        postgresql_where=sa.text("decision <> 'APPROVE'"),
    )


def downgrade() -> None:
    op.drop_index("ix_transactions_flagged", table_name="transactions")
    op.drop_index("ix_transactions_company_scored_keyset", table_name="transactions")
    op.drop_index("ix_transactions_company_occurred", table_name="transactions")
    op.drop_table("transactions")
