"""Harden receipt ingestion identity, idempotency, and audit retention."""

import sqlalchemy as sa

from alembic import op

revision = "0003_harden_receipt_ingestion"
down_revision = "0002_receipt_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    naming = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
    with op.batch_alter_table("audit_events", naming_convention=naming) as batch:
        batch.drop_constraint("fk_audit_events_expense_id_expenses", type_="foreignkey")
        batch.create_foreign_key(
            "fk_audit_events_expense_id_expenses",
            "expenses",
            ["expense_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("receipts") as batch:
        batch.add_column(sa.Column("idempotency_key", sa.String(length=100), nullable=True))
        batch.add_column(
            sa.Column("scan_status", sa.String(length=30), nullable=False, server_default="POC_NOT_SCANNED")
        )
        batch.create_index("ix_receipts_idempotency_key", ["idempotency_key"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("receipts") as batch:
        batch.drop_index("ix_receipts_idempotency_key")
        batch.drop_column("scan_status")
        batch.drop_column("idempotency_key")
    naming = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
    with op.batch_alter_table("audit_events", naming_convention=naming) as batch:
        batch.drop_constraint("fk_audit_events_expense_id_expenses", type_="foreignkey")
        batch.create_foreign_key(
            "fk_audit_events_expense_id_expenses",
            "expenses",
            ["expense_id"],
            ["id"],
            ondelete="CASCADE",
        )
