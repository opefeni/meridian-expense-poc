"""harden netsuite posting lifecycle

Revision ID: 0014_harden_netsuite_posting
Revises: 0013_netsuite_posting
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_harden_netsuite_posting"
down_revision: str | None = "0013_netsuite_posting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("netsuite_postings") as batch:
        batch.drop_constraint("ck_netsuite_posting_status", type_="check")
        batch.create_check_constraint(
            "ck_netsuite_posting_status",
            "status IN ('PENDING','POSTED','FAILED','UNCERTAIN','RECONCILING')",
        )
        batch.add_column(sa.Column("request_snapshot_hash", sa.String(length=64), nullable=False, server_default=""))
        batch.add_column(sa.Column("response_snapshot_hash", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "netsuite_posting_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("posting_id", sa.Integer(), sa.ForeignKey("netsuite_postings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("operation", sa.String(length=20), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False, server_default="STARTED"),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("external_reference", sa.String(length=100), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('STARTED','POSTED','FAILED','UNCERTAIN','NOT_FOUND')",
            name="ck_netsuite_attempt_outcome",
        ),
    )
    op.create_index("ix_netsuite_posting_attempts_posting_id", "netsuite_posting_attempts", ["posting_id"])


def downgrade() -> None:
    op.drop_index("ix_netsuite_posting_attempts_posting_id", table_name="netsuite_posting_attempts")
    op.drop_table("netsuite_posting_attempts")
    with op.batch_alter_table("netsuite_postings") as batch:
        batch.drop_column("last_reconciled_at")
        batch.drop_column("response_snapshot_hash")
        batch.drop_column("request_snapshot_hash")
        batch.drop_constraint("ck_netsuite_posting_status", type_="check")
        batch.create_check_constraint(
            "ck_netsuite_posting_status",
            "status IN ('PENDING','POSTED','FAILED','UNCERTAIN')",
        )
