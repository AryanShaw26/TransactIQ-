"""alerts table

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17 00:03:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("alert_id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("company_id", sa.Text(), nullable=False),
        sa.Column("txn_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'OPEN'"), nullable=False),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("resolved_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint("severity IN ('MEDIUM','HIGH')", name="ck_alerts_severity"),
        sa.CheckConstraint("status IN ('OPEN','CONFIRMED_FRAUD','FALSE_POSITIVE')", name="ck_alerts_status"),
        sa.CheckConstraint(
            "(status = 'OPEN' AND resolved_at IS NULL) OR (status <> 'OPEN' AND resolved_at IS NOT NULL)",
            name="ck_alerts_resolution",
        ),
        sa.CheckConstraint("note IS NULL OR char_length(note) <= 2000", name="ck_alerts_note"),
        sa.ForeignKeyConstraint(
            ["company_id", "txn_id"],
            ["transactions.company_id", "transactions.txn_id"],
            name="fk_alerts_company_txn",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["users.user_id"], name="fk_alerts_reviewer_id_users", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("alert_id", name="pk_alerts"),
        sa.UniqueConstraint("txn_id", name="uq_alerts_txn"),
    )
    op.create_index(
        "ix_alerts_company_status_created", "alerts", ["company_id", "status", sa.text("created_at DESC")]
    )


def downgrade() -> None:
    op.drop_index("ix_alerts_company_status_created", table_name="alerts")
    op.drop_table("alerts")
