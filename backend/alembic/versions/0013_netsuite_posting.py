"""add mock NetSuite posting evidence

Revision ID: 0013_netsuite_posting
Revises: 0012_harden_adp_exports
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_netsuite_posting"
down_revision: str | None = "0012_harden_adp_exports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "netsuite_postings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("expense_id", sa.Integer(), nullable=True),
        sa.Column("original_expense_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("adapter_version", sa.String(length=30), nullable=False),
        sa.Column("payload_schema_version", sa.String(length=40), nullable=False),
        sa.Column("request_snapshot", sa.JSON(), nullable=False),
        sa.Column("response_snapshot", sa.JSON(), nullable=False),
        sa.Column("external_reference", sa.String(length=100), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("posted_by_employee_number", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING','POSTED','FAILED','UNCERTAIN')",
            name="ck_netsuite_posting_status",
        ),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("expense_id"),
        sa.UniqueConstraint("original_expense_id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("external_reference"),
    )
    op.create_index("ix_netsuite_postings_expense_id", "netsuite_postings", ["expense_id"])
    op.create_index(
        "ix_netsuite_postings_original_expense_id",
        "netsuite_postings",
        ["original_expense_id"],
    )
    op.create_index("ix_netsuite_postings_idempotency_key", "netsuite_postings", ["idempotency_key"])
    op.create_index(
        "ix_netsuite_postings_request_fingerprint",
        "netsuite_postings",
        ["request_fingerprint"],
    )
    op.create_index("ix_netsuite_postings_status", "netsuite_postings", ["status"])


def downgrade() -> None:
    op.drop_index("ix_netsuite_postings_status", table_name="netsuite_postings")
    op.drop_index("ix_netsuite_postings_request_fingerprint", table_name="netsuite_postings")
    op.drop_index("ix_netsuite_postings_idempotency_key", table_name="netsuite_postings")
    op.drop_index("ix_netsuite_postings_original_expense_id", table_name="netsuite_postings")
    op.drop_index("ix_netsuite_postings_expense_id", table_name="netsuite_postings")
    op.drop_table("netsuite_postings")
