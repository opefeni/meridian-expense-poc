from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NetSuitePosting(Base):
    __tablename__ = "netsuite_postings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','POSTED','FAILED','UNCERTAIN','RECONCILING')",
            name="ck_netsuite_posting_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL"), unique=True, nullable=True, index=True
    )
    original_expense_id: Mapped[int] = mapped_column(nullable=False, unique=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    adapter_version: Mapped[str] = mapped_column(String(30), nullable=False)
    payload_schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    request_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    request_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    response_snapshot: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    response_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    posted_by_employee_number: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NetSuitePostingAttempt(Base):
    __tablename__ = "netsuite_posting_attempts"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('STARTED','POSTED','FAILED','UNCERTAIN','NOT_FOUND')",
            name="ck_netsuite_attempt_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    posting_id: Mapped[int] = mapped_column(
        ForeignKey("netsuite_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, default="STARTED")
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    external_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
