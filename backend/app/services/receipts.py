from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.models import AuditEvent, Employee, Expense, Receipt
from app.repositories.receipts import ReceiptRepository
from app.security.malware import MalwareScanner
from app.services.upload_validation import ValidatedUpload
from app.storage.base import ReceiptStorage


class ReceiptService:
    def __init__(
        self,
        repo: ReceiptRepository,
        storage: ReceiptStorage,
        settings: Settings,
        scanner: MalwareScanner,
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.settings = settings
        self.scanner = scanner

    def ingest(
        self,
        employee: Employee,
        upload: ValidatedUpload,
        idempotency_key: str | None,
    ) -> tuple[Expense, Receipt]:
        if idempotency_key:
            existing = self.repo.find_by_idempotency_key(idempotency_key, employee.id)
            if existing is not None:
                upload.cleanup()
                return existing

        key: str | None = None
        try:
            scan_status = self.scanner.scan(upload.temp_path)
            key = self.storage.save_temp(upload.temp_path, upload.extension)
            expense = Expense(employee_id=employee.id)
            self.repo.add(expense)
            self.repo.flush()
            receipt = Receipt(
                expense_id=expense.id,
                original_filename=upload.original_filename,
                storage_key=key,
                idempotency_key=idempotency_key,
                mime_type=upload.mime_type,
                scan_status=scan_status,
                size_bytes=upload.size_bytes,
                sha256=upload.sha256,
                uploaded_by_employee_id=employee.id,
                retention_until=datetime.now(UTC) + timedelta(days=self.settings.receipt_retention_days),
            )
            audit = AuditEvent(
                expense_id=expense.id,
                actor_type="EMPLOYEE",
                actor_id=employee.employee_number,
                action="RECEIPT_UPLOADED",
                details={
                    "filename": upload.original_filename,
                    "mime_type": upload.mime_type,
                    "size_bytes": upload.size_bytes,
                    "sha256": upload.sha256,
                    "storage_key": key,
                },
            )
            self.repo.add(receipt, audit)
            self.repo.commit()
            self.repo.refresh(expense)
            self.repo.refresh(receipt)
            return expense, receipt
        except Exception:
            self.repo.rollback()
            if key is not None:
                self.storage.delete(key)
            upload.cleanup()
            raise

    def list_for_employee(
        self, employee: Employee, *, limit: int, offset: int
    ) -> tuple[list[tuple[Expense, Receipt]], int]:
        return self.repo.list_for_employee(employee.id, limit=limit, offset=offset)

    def get_for_employee(self, expense_id: int, employee: Employee) -> tuple[Expense, Receipt] | None:
        return self.repo.get_for_employee(expense_id, employee.id)
