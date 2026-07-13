"""Add OCR extraction and employee confirmation evidence."""

import sqlalchemy as sa

from alembic import op

revision = "0004_ocr_extraction"
down_revision = "0003_harden_receipt_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ocr_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("expense_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("vendor", sa.String(length=200), nullable=True),
        sa.Column("expense_date", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("tax_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("field_confidence", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("raw_response", sa.JSON(), nullable=False),
        sa.Column("confirmed_by_employee_id", sa.Integer(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_ocr_confidence_range"),
        sa.CheckConstraint("length(currency) = 3", name="ck_ocr_currency_length"),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["confirmed_by_employee_id"], ["employees.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("expense_id"),
    )
    op.create_index("ix_ocr_results_expense_id", "ocr_results", ["expense_id"], unique=True)
    op.create_index("ix_ocr_results_status", "ocr_results", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ocr_results_status", table_name="ocr_results")
    op.drop_index("ix_ocr_results_expense_id", table_name="ocr_results")
    op.drop_table("ocr_results")
