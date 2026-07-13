"""harden gl governance

Revision ID: 0009
Revises: 0008
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_harden_gl_governance"
down_revision: str | None = "0008_gl_recommendation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("gl_accounts") as batch:
        batch.add_column(sa.Column("legal_entity", sa.String(50), nullable=False, server_default="MERIDIAN-CA"))
        batch.add_column(sa.Column("currency", sa.String(3), nullable=False, server_default="CAD"))
        batch.add_column(sa.Column("mapping_version", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("effective_from", sa.Date(), nullable=False, server_default="2000-01-01"))
        batch.add_column(sa.Column("effective_to", sa.Date(), nullable=True))
        batch.add_column(sa.Column("created_by", sa.String(100), nullable=False, server_default="system-seed"))
        batch.add_column(sa.Column("approved_by", sa.String(100), nullable=False, server_default="finance-controller"))
        batch.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()))

    with op.batch_alter_table("gl_recommendations") as batch:
        batch.alter_column("confidence", new_column_name="match_score")
        batch.drop_constraint("ck_gl_recommendation_confidence", type_="check")
        batch.create_check_constraint("ck_gl_recommendation_match_score", "match_score >= 0 AND match_score <= 1")
        batch.create_check_constraint(
            "ck_gl_recommendation_status",
            "status IN ('PROPOSED','CONFIRMED','OVERRIDDEN','REJECTED')",
        )
        batch.add_column(sa.Column("mapping_snapshot", sa.JSON(), nullable=False, server_default="{}"))
        batch.add_column(sa.Column("snapshot_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("reviewed_by", sa.String(100), nullable=True))
        batch.add_column(sa.Column("review_reason", sa.String(500), nullable=True))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
        batch.drop_column("confirmed_by")
        batch.drop_column("confirmed_at")
    op.execute("UPDATE gl_recommendations SET snapshot_hash = printf('%064d', id) WHERE snapshot_hash IS NULL")
    with op.batch_alter_table("gl_recommendations") as batch:
        batch.alter_column("snapshot_hash", nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("gl_recommendations") as batch:
        batch.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("confirmed_by", sa.String(100), nullable=True))
        batch.drop_column("reviewed_at")
        batch.drop_column("review_reason")
        batch.drop_column("reviewed_by")
        batch.drop_column("snapshot_hash")
        batch.drop_column("mapping_snapshot")
        batch.drop_constraint("ck_gl_recommendation_status", type_="check")
        batch.drop_constraint("ck_gl_recommendation_match_score", type_="check")
        batch.alter_column("match_score", new_column_name="confidence")
        batch.create_check_constraint("ck_gl_recommendation_confidence", "confidence >= 0 AND confidence <= 1")
    with op.batch_alter_table("gl_accounts") as batch:
        for column in ["updated_at", "approved_by", "created_by", "effective_to", "effective_from", "mapping_version", "currency", "legal_entity"]:
            batch.drop_column(column)
