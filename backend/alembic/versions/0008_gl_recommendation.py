"""gl recommendation

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_gl_recommendation"
down_revision: str | None = "0007_harden_policy_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gl_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("cost_center", sa.String(length=50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_gl_accounts_code", "gl_accounts", ["code"], unique=True)
    op.create_index("ix_gl_accounts_category", "gl_accounts", ["category"])
    op.create_index("ix_gl_accounts_cost_center", "gl_accounts", ["cost_center"])
    op.create_table(
        "gl_recommendations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("expense_id", sa.Integer(), nullable=True),
        sa.Column("original_expense_id", sa.Integer(), nullable=False),
        sa.Column("gl_account_id", sa.Integer(), nullable=True),
        sa.Column("recommended_code", sa.String(length=20), nullable=False),
        sa.Column("recommended_name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("cost_center", sa.String(length=50), nullable=False),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PROPOSED"),
        sa.Column("reason_codes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("provenance", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("confirmed_by", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_gl_recommendation_confidence"),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["gl_account_id"], ["gl_accounts.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("expense_id"),
    )
    op.create_index("ix_gl_recommendations_expense_id", "gl_recommendations", ["expense_id"], unique=True)
    op.create_index(
        "ix_gl_recommendations_original_expense_id", "gl_recommendations", ["original_expense_id"]
    )
    op.create_index("ix_gl_recommendations_recommended_code", "gl_recommendations", ["recommended_code"])
    op.create_index("ix_gl_recommendations_status", "gl_recommendations", ["status"])


def downgrade() -> None:
    op.drop_table("gl_recommendations")
    op.drop_table("gl_accounts")
