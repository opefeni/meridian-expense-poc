"""Add explainable policy evaluation results."""

from decimal import Decimal

import sqlalchemy as sa

from alembic import op

revision = "0006_policy_evaluation"
down_revision = "0005_harden_ocr_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE policy_rules SET category = 'Lodging' WHERE category = 'Hotel'")
    op.execute("UPDATE policy_rules SET category = 'Transportation' WHERE category = 'Ground Transport'")
    op.create_table(
        "policy_evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "expense_id",
            sa.Integer(),
            sa.ForeignKey("expenses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "policy_rule_id",
            sa.Integer(),
            sa.ForeignKey("policy_rules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("expense_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("variance_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("expense_amount >= 0", name="ck_policy_eval_amount_nonnegative"),
        sa.CheckConstraint(
            "limit_amount IS NULL OR limit_amount >= 0", name="ck_policy_eval_limit_nonnegative"
        ),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_eval_currency_length"),
        sa.UniqueConstraint("expense_id", name="uq_policy_evaluation_expense"),
    )
    op.create_index("ix_policy_evaluations_expense_id", "policy_evaluations", ["expense_id"])
    op.create_index("ix_policy_evaluations_decision", "policy_evaluations", ["decision"])

    policy_rules = sa.table(
        "policy_rules",
        sa.column("category", sa.String),
        sa.column("limit_amount", sa.Numeric),
        sa.column("currency", sa.String),
        sa.column("approval_required_above_limit", sa.Boolean),
    )
    op.bulk_insert(
        policy_rules,
        [
            {
                "category": "Other",
                "limit_amount": Decimal("50.00"),
                "currency": "CAD",
                "approval_required_above_limit": True,
            }
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_policy_evaluations_decision", table_name="policy_evaluations")
    op.drop_index("ix_policy_evaluations_expense_id", table_name="policy_evaluations")
    op.drop_table("policy_evaluations")
    op.execute("DELETE FROM policy_rules WHERE category = 'Other'")
    op.execute("UPDATE policy_rules SET category = 'Hotel' WHERE category = 'Lodging'")
    op.execute("UPDATE policy_rules SET category = 'Ground Transport' WHERE category = 'Transportation'")
