"""Initial schema."""

import sqlalchemy as sa

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_number", sa.String(50), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("manager_email", sa.String(320), nullable=True),
        sa.Column("cost_center", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(employee_number) > 0", name="ck_employee_number_not_empty"),
        sa.CheckConstraint("length(full_name) > 0", name="ck_employee_name_not_empty"),
        sa.UniqueConstraint("employee_number"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_employees_employee_number", "employees", ["employee_number"])
    op.create_table(
        "policy_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("limit_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("approval_required_above_limit", sa.Boolean(), nullable=False),
        sa.CheckConstraint("limit_amount >= 0", name="ck_policy_limit_non_negative"),
        sa.CheckConstraint("length(currency) = 3", name="ck_policy_currency_length"),
        sa.UniqueConstraint("category"),
    )
    op.create_index("ix_policy_rules_category", "policy_rules", ["category"])
    op.create_table(
        "expenses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("vendor", sa.String(200), nullable=True),
        sa.Column("expense_date", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "UPLOADED",
                "OCR_COMPLETED",
                "EMPLOYEE_CONFIRMED",
                "POLICY_CHECKED",
                "GL_ASSIGNED",
                "PENDING_APPROVAL",
                "APPROVED",
                "REJECTED",
                "POSTED",
                "FAILED",
                name="expensestatus",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount IS NULL OR amount >= 0", name="ck_expense_amount_non_negative"),
        sa.CheckConstraint("length(currency) = 3", name="ck_expense_currency_length"),
    )
    op.create_index("ix_expenses_employee_id", "expenses", ["employee_id"])
    op.create_index("ix_expenses_status", "expenses", ["status"])


def downgrade() -> None:
    op.drop_table("expenses")
    op.drop_table("policy_rules")
    op.drop_table("employees")
