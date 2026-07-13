from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GlRecommendation(Base):
    __tablename__ = "gl_recommendations"
    __table_args__ = (
        CheckConstraint("match_score >= 0 AND match_score <= 1", name="ck_gl_recommendation_match_score"),
        CheckConstraint(
            "status IN ('PROPOSED','CONFIRMED','OVERRIDDEN','REJECTED')",
            name="ck_gl_recommendation_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL"), unique=True, nullable=True, index=True
    )
    original_expense_id: Mapped[int] = mapped_column(nullable=False, index=True)
    gl_account_id: Mapped[int | None] = mapped_column(ForeignKey("gl_accounts.id", ondelete="SET NULL"), nullable=True)
    recommended_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    recommended_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    cost_center: Mapped[str] = mapped_column(String(50), nullable=False)
    match_score: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED", index=True)
    reason_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    provenance: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    mapping_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
