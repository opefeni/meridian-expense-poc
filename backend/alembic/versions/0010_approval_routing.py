"""approval routing

Revision ID: 0010_approval_routing
Revises: 0009_harden_gl_governance
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_approval_routing"
down_revision: str | None = "0009_harden_gl_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("expense_id", sa.Integer(), sa.ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_expense_id", sa.Integer(), nullable=False),
        sa.Column("approver_employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approver_employee_number", sa.String(50), nullable=True),
        sa.Column("approver_email", sa.String(320), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("route_code", sa.String(50), nullable=False),
        sa.Column("route_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("reason_codes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("decision_reason", sa.String(500), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','AUTO_APPROVED')", name="ck_approval_status"),
        sa.UniqueConstraint("expense_id"),
    )
    op.create_index("ix_approval_requests_expense_id", "approval_requests", ["expense_id"])
    op.create_index("ix_approval_requests_original_expense_id", "approval_requests", ["original_expense_id"])
    op.create_index("ix_approval_requests_approver_employee_id", "approval_requests", ["approver_employee_id"])
    op.create_index("ix_approval_requests_status", "approval_requests", ["status"])

def downgrade() -> None:
    op.drop_table("approval_requests")
