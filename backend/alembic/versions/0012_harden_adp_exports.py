"""harden payroll CSV exports

Revision ID: 0012_harden_adp_exports
Revises: 0011_adp_csv_exports
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_harden_adp_exports"
down_revision: str | None = "0011_adp_csv_exports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("adp_export_batches") as batch:
        batch.drop_constraint("ck_adp_export_status", type_="check")
        batch.add_column(sa.Column("request_fingerprint", sa.String(64), nullable=True))
        batch.add_column(sa.Column("download_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("last_downloaded_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint(
            "ck_adp_export_status", "status IN ('GENERATED', 'DOWNLOADED')"
        )
        batch.create_check_constraint(
            "ck_adp_download_count_non_negative", "download_count >= 0"
        )
    op.execute(
        "UPDATE adp_export_batches "
        "SET request_fingerprint = sha256, schema_version = 'MERIDIAN-ADP-MOCK-1' "
        "WHERE request_fingerprint IS NULL"
    )
    with op.batch_alter_table("adp_export_batches") as batch:
        batch.alter_column("request_fingerprint", nullable=False)
        batch.create_index(
            "ix_adp_export_batches_request_fingerprint", ["request_fingerprint"]
        )


def downgrade() -> None:
    with op.batch_alter_table("adp_export_batches") as batch:
        batch.drop_index("ix_adp_export_batches_request_fingerprint")
        batch.drop_constraint("ck_adp_download_count_non_negative", type_="check")
        batch.drop_constraint("ck_adp_export_status", type_="check")
        batch.drop_column("last_downloaded_at")
        batch.drop_column("download_count")
        batch.drop_column("request_fingerprint")
        batch.create_check_constraint("ck_adp_export_status", "status = 'GENERATED'")
