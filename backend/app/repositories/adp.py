from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AdpExportBatch,
    AdpExportItem,
    ApprovalRequest,
    AuditEvent,
    Employee,
    Expense,
    GlRecommendation,
)


class AdpExportRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_batch_by_key(self, key: str) -> AdpExportBatch | None:
        return self.db.scalar(select(AdpExportBatch).where(AdpExportBatch.batch_key == key))

    def get_batch(self, batch_id: int) -> AdpExportBatch | None:
        return self.db.get(AdpExportBatch, batch_id)

    def list_batches(self, limit: int, offset: int) -> tuple[list[AdpExportBatch], int]:
        items = list(
            self.db.scalars(
                select(AdpExportBatch)
                .order_by(AdpExportBatch.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        total = self.db.scalar(select(func.count()).select_from(AdpExportBatch)) or 0
        return items, total

    def approved_rows(
        self, expense_ids: list[int]
    ) -> list[tuple[Expense, Employee, GlRecommendation, ApprovalRequest]]:
        stmt = (
            select(Expense, Employee, GlRecommendation, ApprovalRequest)
            .join(Employee, Employee.id == Expense.employee_id)
            .join(
                GlRecommendation,
                (GlRecommendation.original_expense_id == Expense.id)
                & (GlRecommendation.status.in_(["CONFIRMED", "OVERRIDDEN"])),
            )
            .join(
                ApprovalRequest,
                (ApprovalRequest.original_expense_id == Expense.id)
                & (ApprovalRequest.status.in_(["APPROVED", "AUTO_APPROVED"])),
            )
            .where(Expense.id.in_(expense_ids), Expense.status == "APPROVED")
            .order_by(Expense.id)
        )
        return list(self.db.execute(stmt).all())

    def exported_ids(self, expense_ids: list[int]) -> set[int]:
        return set(
            self.db.scalars(
                select(AdpExportItem.original_expense_id).where(
                    AdpExportItem.original_expense_id.in_(expense_ids)
                )
            )
        )

    def item_expense_ids(self, batch_id: int) -> list[int]:
        return list(
            self.db.scalars(
                select(AdpExportItem.original_expense_id)
                .where(AdpExportItem.batch_id == batch_id)
                .order_by(AdpExportItem.row_number)
            )
        )

    def record_download(self, batch: AdpExportBatch, actor_id: str) -> None:
        batch.status = "DOWNLOADED"
        batch.download_count += 1
        batch.last_downloaded_at = datetime.now(UTC)
        expense_ids = self.item_expense_ids(batch.id)
        for expense_id in expense_ids:
            self.db.add(
                AuditEvent(
                    expense_id=expense_id,
                    actor_type="PAYROLL",
                    actor_id=actor_id,
                    action="ADP_CSV_DOWNLOADED",
                    details={"batch_id": batch.id, "sha256": batch.sha256},
                )
            )

    def add(self, value: object) -> None:
        self.db.add(value)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def refresh(self, value: object) -> None:
        self.db.refresh(value)
