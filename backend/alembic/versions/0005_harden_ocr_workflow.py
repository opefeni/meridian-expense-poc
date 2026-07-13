"""Harden OCR workflow with job lifecycle and retained evidence."""

import sqlalchemy as sa

from alembic import op

revision = "0005_harden_ocr_workflow"
down_revision = "0004_ocr_extraction"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ocr_results", recreate="always") as batch:
        batch.alter_column("expense_id", existing_type=sa.Integer(), nullable=False)
        batch.add_column(sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("error_code", sa.String(80), nullable=True))
        batch.add_column(sa.Column("error_message", sa.String(300), nullable=True))
        batch.add_column(sa.Column("extracted_text", sa.Text(), nullable=False, server_default=""))
        batch.add_column(
            sa.Column("prompt_injection_detected", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.add_column(sa.Column("latency_ms", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint("ck_ocr_attempt_nonnegative", "attempt_count >= 0")


def downgrade() -> None:
    with op.batch_alter_table("ocr_results", recreate="always") as batch:
        batch.drop_constraint("ck_ocr_attempt_nonnegative", type_="check")
        for name in (
            "completed_at",
            "started_at",
            "latency_ms",
            "prompt_injection_detected",
            "extracted_text",
            "error_message",
            "error_code",
            "attempt_count",
        ):
            batch.drop_column(name)
