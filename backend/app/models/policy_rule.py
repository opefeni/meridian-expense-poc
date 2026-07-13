from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PolicyRule(Base):
    __tablename__ = "policy_rules"
    __table_args__ = (
        CheckConstraint("limit_amount >= 0", name="ck_policy_limit_non_negative"),
        CheckConstraint("length(currency) = 3", name="ck_policy_currency_length"),
        CheckConstraint("version > 0", name="ck_policy_version_positive"),
        UniqueConstraint(
            "policy_code",
            "version",
            name="uq_policy_rule_code_version",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_code: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="CAD", nullable=False)
    approval_required_above_limit: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    jurisdiction: Mapped[str] = mapped_column(String(30), default="CA-AB", nullable=False)
    employee_group: Mapped[str] = mapped_column(String(50), default="ALL", nullable=False)
    cost_center: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(100), default="system-seed", nullable=False)
    approved_by: Mapped[str] = mapped_column(String(100), default="finance-controller", nullable=False)
