"""governed ADP CSV exports

Revision ID: 0011_adp_csv_exports
Revises: 0010_approval_routing
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_adp_csv_exports"
down_revision: str | None = "0010_approval_routing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "adp_export_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_key", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("generated_by_employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="SET NULL"), nullable=True),
        sa.Column("generated_by_employee_number", sa.String(50), nullable=False),
        sa.Column("file_name", sa.String(160), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("csv_content", sa.Text(), nullable=False),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("status = 'GENERATED'", name="ck_adp_export_status"),
        sa.CheckConstraint("row_count > 0", name="ck_adp_export_rows_positive"),
        sa.CheckConstraint("total_amount >= 0", name="ck_adp_export_total_non_negative"),
        sa.UniqueConstraint("batch_key"),
    )
    op.create_index("ix_adp_export_batches_batch_key", "adp_export_batches", ["batch_key"])
    op.create_table(
        "adp_export_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("adp_export_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expense_id", sa.Integer(), sa.ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_expense_id", sa.Integer(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.CheckConstraint("row_number > 0", name="ck_adp_export_row_positive"),
        sa.UniqueConstraint("original_expense_id"),
    )
    op.create_index("ix_adp_export_items_batch_id", "adp_export_items", ["batch_id"])
    op.create_index("ix_adp_export_items_expense_id", "adp_export_items", ["expense_id"])
    op.create_index("ix_adp_export_items_original_expense_id", "adp_export_items", ["original_expense_id"])


def downgrade() -> None:
    op.drop_table("adp_export_items")
    op.drop_table("adp_export_batches")
