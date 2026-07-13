from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PolicyEvaluation(Base):
    __tablename__ = "policy_evaluations"
    __table_args__ = (
        CheckConstraint("expense_amount >= 0", name="ck_policy_eval_amount_nonnegative"),
        CheckConstraint(
            "limit_amount IS NULL OR limit_amount >= 0",
            name="ck_policy_eval_limit_nonnegative",
        ),
        CheckConstraint("length(currency) = 3", name="ck_policy_eval_currency_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
        index=True,
    )
    original_expense_id: Mapped[int] = mapped_column(nullable=False, index=True)
    policy_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("policy_rules.id", ondelete="SET NULL"), nullable=True
    )
    policy_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    policy_version: Mapped[int | None] = mapped_column(nullable=True)
    decision: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    expense_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    limit_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    variance_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    approval_required: Mapped[bool] = mapped_column(nullable=False, default=False)
    processing_hold: Mapped[bool] = mapped_column(nullable=False, default=False)
    downstream_allowed: Mapped[bool] = mapped_column(nullable=False, default=True)
    reason_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    rule_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
