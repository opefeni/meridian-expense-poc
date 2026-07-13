"""Harden policy semantics, versioning, holds, and evidence retention."""

import sqlalchemy as sa

from alembic import op

revision = "0007_harden_policy_engine"
down_revision = "0006_policy_evaluation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "policy_rules_v2",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("policy_code", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("approval_required_above_limit", sa.Boolean(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("jurisdiction", sa.String(30), nullable=False),
        sa.Column("employee_group", sa.String(50), nullable=False),
        sa.Column("cost_center", sa.String(50), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
        sa.Column("approved_by", sa.String(100), nullable=False),
        sa.CheckConstraint("limit_amount >= 0", name="ck_policy_limit_non_negative"),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_currency_length"),
        sa.CheckConstraint("version > 0", name="ck_policy_version_positive"),
        sa.UniqueConstraint("policy_code", "version", name="uq_policy_rule_code_version"),
    )
    op.execute(
        """
        INSERT INTO policy_rules_v2 (
            id, policy_code, version, category, limit_amount, currency,
            approval_required_above_limit, effective_from, effective_to,
            jurisdiction, employee_group, cost_center, is_active, created_by, approved_by
        )
        SELECT
            id,
            'EXP-' || UPPER(REPLACE(category, ' ', '-')),
            1,
            category,
            limit_amount,
            currency,
            approval_required_above_limit,
            '2000-01-01',
            NULL,
            'CA-AB',
            'ALL',
            NULL,
            1,
            'system-seed',
            'finance-controller'
        FROM policy_rules
        """
    )
    op.drop_index("ix_policy_rules_category", table_name="policy_rules")
    op.drop_table("policy_rules")
    op.rename_table("policy_rules_v2", "policy_rules")
    op.create_index("ix_policy_rules_category", "policy_rules", ["category"])
    op.create_index("ix_policy_rules_policy_code", "policy_rules", ["policy_code"])

    op.create_table(
        "policy_evaluations_v2",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "expense_id",
            sa.Integer(),
            sa.ForeignKey("expenses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("original_expense_id", sa.Integer(), nullable=False),
        sa.Column(
            "policy_rule_id",
            sa.Integer(),
            sa.ForeignKey("policy_rules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("policy_code", sa.String(80), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=True),
        sa.Column("decision", sa.String(40), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("expense_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("variance_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("processing_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("downstream_allowed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reason_codes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("snapshot_hash", sa.String(64), nullable=False),
        sa.Column(
            "evaluated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("expense_amount >= 0", name="ck_policy_eval_amount_nonnegative"),
        sa.CheckConstraint(
            "limit_amount IS NULL OR limit_amount >= 0",
            name="ck_policy_eval_limit_nonnegative",
        ),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_eval_currency_length"),
        sa.UniqueConstraint("expense_id", name="uq_policy_evaluation_expense"),
    )
    op.execute(
        """
        INSERT INTO policy_evaluations_v2 (
            id, expense_id, original_expense_id, policy_rule_id, policy_code,
            policy_version, decision, category, expense_amount, currency,
            limit_amount, variance_amount, approval_required, processing_hold,
            downstream_allowed, reason_codes, reasons, rule_snapshot, snapshot_hash,
            evaluated_at
        )
        SELECT
            pe.id,
            pe.expense_id,
            pe.expense_id,
            pe.policy_rule_id,
            pr.policy_code,
            pr.version,
            pe.decision,
            pe.category,
            pe.expense_amount,
            pe.currency,
            pe.limit_amount,
            pe.variance_amount,
            pe.approval_required,
            CASE WHEN pe.decision = 'MANUAL_REVIEW' THEN 1 ELSE 0 END,
            CASE WHEN pe.decision = 'MANUAL_REVIEW' THEN 0 ELSE 1 END,
            '[]',
            pe.reasons,
            pe.rule_snapshot,
            LOWER(HEX(RANDOMBLOB(32))),
            pe.evaluated_at
        FROM policy_evaluations pe
        LEFT JOIN policy_rules pr ON pr.id = pe.policy_rule_id
        """
    )
    op.drop_index("ix_policy_evaluations_decision", table_name="policy_evaluations")
    op.drop_index("ix_policy_evaluations_expense_id", table_name="policy_evaluations")
    op.drop_table("policy_evaluations")
    op.rename_table("policy_evaluations_v2", "policy_evaluations")
    op.create_index("ix_policy_evaluations_expense_id", "policy_evaluations", ["expense_id"])
    op.create_index(
        "ix_policy_evaluations_original_expense_id",
        "policy_evaluations",
        ["original_expense_id"],
    )
    op.create_index("ix_policy_evaluations_decision", "policy_evaluations", ["decision"])


def downgrade() -> None:
    op.create_table(
        "policy_evaluations_v1",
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
        sa.Column("decision", sa.String(40), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("expense_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("variance_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "evaluated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("expense_amount >= 0", name="ck_policy_eval_amount_nonnegative"),
        sa.CheckConstraint(
            "limit_amount IS NULL OR limit_amount >= 0",
            name="ck_policy_eval_limit_nonnegative",
        ),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_eval_currency_length"),
        sa.UniqueConstraint("expense_id", name="uq_policy_evaluation_expense"),
    )
    op.execute(
        """
        INSERT INTO policy_evaluations_v1 (
            id, expense_id, policy_rule_id, decision, category, expense_amount,
            currency, limit_amount, variance_amount, approval_required, reasons,
            rule_snapshot, evaluated_at
        )
        SELECT
            id, expense_id, policy_rule_id, decision, category, expense_amount,
            currency, limit_amount, variance_amount, approval_required, reasons,
            rule_snapshot, evaluated_at
        FROM policy_evaluations
        WHERE expense_id IS NOT NULL
        """
    )
    op.drop_index("ix_policy_evaluations_decision", table_name="policy_evaluations")
    op.drop_index("ix_policy_evaluations_original_expense_id", table_name="policy_evaluations")
    op.drop_index("ix_policy_evaluations_expense_id", table_name="policy_evaluations")
    op.drop_table("policy_evaluations")
    op.rename_table("policy_evaluations_v1", "policy_evaluations")
    op.create_index("ix_policy_evaluations_expense_id", "policy_evaluations", ["expense_id"])
    op.create_index("ix_policy_evaluations_decision", "policy_evaluations", ["decision"])

    op.create_table(
        "policy_rules_v1",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("approval_required_above_limit", sa.Boolean(), nullable=False),
        sa.CheckConstraint("limit_amount >= 0", name="ck_policy_limit_non_negative"),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_currency_length"),
        sa.UniqueConstraint("category"),
    )
    op.execute(
        """
        INSERT INTO policy_rules_v1 (
            id, category, limit_amount, currency, approval_required_above_limit
        )
        SELECT id, category, limit_amount, currency, approval_required_above_limit
        FROM policy_rules
        WHERE version = 1
        """
    )
    op.drop_index("ix_policy_rules_policy_code", table_name="policy_rules")
    op.drop_index("ix_policy_rules_category", table_name="policy_rules")
    op.drop_table("policy_rules")
    op.rename_table("policy_rules_v1", "policy_rules")
    op.create_index("ix_policy_rules_category", "policy_rules", ["category"])
