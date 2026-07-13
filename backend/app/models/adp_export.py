from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AdpExportBatch(Base):
    __tablename__ = "adp_export_batches"
    __table_args__ = (
        CheckConstraint("status IN ('GENERATED', 'DOWNLOADED')", name="ck_adp_export_status"),
        CheckConstraint("row_count > 0", name="ck_adp_export_rows_positive"),
        CheckConstraint("download_count >= 0", name="ck_adp_download_count_non_negative"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20), default="GENERATED")
    generated_by_employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )
    generated_by_employee_number: Mapped[str] = mapped_column(String(50))
    file_name: Mapped[str] = mapped_column(String(160))
    row_count: Mapped[int] = mapped_column(Integer)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3))
    sha256: Mapped[str] = mapped_column(String(64))
    csv_content: Mapped[str] = mapped_column(Text)
    schema_version: Mapped[str] = mapped_column(String(32), default="MERIDIAN-ADP-MOCK-1")
    download_count: Mapped[int] = mapped_column(Integer, default=0)
    last_downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdpExportItem(Base):
    __tablename__ = "adp_export_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("adp_export_batches.id", ondelete="CASCADE"), index=True
    )
    expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    original_expense_id: Mapped[int] = mapped_column(unique=True, index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict[str, object]] = mapped_column(JSON)
