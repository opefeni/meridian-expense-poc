from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pycountry

from app.models import AuditEvent, Employee, OcrResult
from app.ocr.provider import OcrProvider, OcrProviderError
from app.repositories.ocr import OcrRepository
from app.schemas.ocr import OcrConfirmationRequest
from app.storage.base import ReceiptStorage
from app.workflow.engine import ExpenseWorkflow
from app.workflow.states import ExpenseStatus

ALLOWED_CATEGORIES = {"Meals", "Lodging", "Transportation", "Other"}


class OcrService:
    def __init__(self, repo: OcrRepository, storage: ReceiptStorage, provider: OcrProvider) -> None:
        self.repo = repo
        self.storage = storage
        self.provider = provider

    def enqueue(self, expense_id: int, employee: Employee) -> OcrResult | None:
        owned = self.repo.get_owned_expense(expense_id, employee.id)
        if owned is None:
            return None
        expense, _ = owned
        existing = self.repo.get_result(expense_id)
        if existing is not None:
            return existing
        if expense.status != ExpenseStatus.UPLOADED:
            raise ValueError("OCR can only start from UPLOADED")
        return self.repo.create_pending(expense_id)

    def process(self, expense_id: int, timeout_seconds: int, max_attempts: int) -> OcrResult:
        result = self.repo.get_result(expense_id)
        if result is None:
            raise ValueError("OCR job does not exist")
        if result.status in {"COMPLETED", "CONFIRMED", "PROCESSING"}:
            return result
        owned = self.repo.get_owned_expense(expense_id, self._employee_id(expense_id))
        if owned is None:
            raise ValueError("Expense evidence is unavailable")
        expense, receipt = owned
        result.status = "PROCESSING"
        result.started_at = datetime.now(UTC)
        result.provider = self.provider.name
        result.model_name = self.provider.model_name
        self.repo.commit()

        last_error: OcrProviderError | None = None
        for attempt in range(1, max_attempts + 1):
            result.attempt_count = attempt
            self.repo.commit()
            try:
                extracted = self.provider.extract(
                    Path(self.storage.resolve(receipt.storage_key)), receipt.mime_type, timeout_seconds
                )
                self._complete(result, expense, extracted)
                return result
            except OcrProviderError as exc:
                last_error = exc
                if not exc.transient or attempt >= max_attempts:
                    break

        assert last_error is not None
        result.status = "FAILED"
        result.error_code = last_error.code
        result.error_message = str(last_error)[:300]
        result.completed_at = datetime.now(UTC)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="SYSTEM",
                actor_id="ocr-service",
                action="OCR_FAILED",
                details={
                    "provider": self.provider.name,
                    "code": last_error.code,
                    "attempts": result.attempt_count,
                },
            )
        )
        self.repo.commit()
        self.repo.refresh(result)
        return result

    def _employee_id(self, expense_id: int) -> int:
        # Internal job processing retrieves the owner from the expense row.
        expense = self.repo.get_expense(expense_id)
        if expense is None:
            raise ValueError("Expense does not exist")
        return expense.employee_id

    def _complete(self, result: OcrResult, expense: object, extracted: object) -> None:
        from app.models import Expense
        from app.ocr.provider import OcrExtraction

        assert isinstance(expense, Expense)
        assert isinstance(extracted, OcrExtraction)
        result.status = "COMPLETED"
        result.vendor = extracted.vendor
        result.expense_date = extracted.expense_date
        result.amount = extracted.amount
        result.currency = extracted.currency
        result.tax_amount = extracted.tax_amount
        result.category = extracted.category
        result.confidence = extracted.confidence
        result.field_confidence = extracted.field_confidence
        result.warnings = extracted.warnings
        result.raw_response = self._safe_raw(extracted.raw_response)
        result.extracted_text = extracted.extracted_text
        result.prompt_injection_detected = extracted.prompt_injection_detected
        result.latency_ms = extracted.latency_ms
        result.error_code = None
        result.error_message = None
        result.completed_at = datetime.now(UTC)
        expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.OCR_COMPLETED)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="SYSTEM",
                actor_id="ocr-service",
                action="OCR_COMPLETED",
                details={
                    "provider": self.provider.name,
                    "model": self.provider.model_name,
                    "confidence": extracted.confidence,
                    "latency_ms": extracted.latency_ms,
                    "prompt_injection_detected": extracted.prompt_injection_detected,
                },
            )
        )
        self.repo.commit()
        self.repo.refresh(result)

    @staticmethod
    def _safe_raw(raw: dict[str, object]) -> dict[str, object]:
        allowed = {"engine", "line_count", "page_count", "usage"}
        return {key: value for key, value in raw.items() if key in allowed}

    def get(self, expense_id: int, employee: Employee) -> OcrResult | None:
        if self.repo.get_owned_expense(expense_id, employee.id) is None:
            return None
        return self.repo.get_result(expense_id)

    def confirm(
        self, expense_id: int, employee: Employee, payload: OcrConfirmationRequest
    ) -> OcrResult | None:
        owned = self.repo.get_owned_expense(expense_id, employee.id)
        result = self.repo.get_result(expense_id)
        if owned is None or result is None:
            return None
        expense, _ = owned
        if expense.status != ExpenseStatus.OCR_COMPLETED or result.status != "COMPLETED":
            raise ValueError("OCR result is not awaiting employee confirmation")
        if payload.expense_date > date.today() + timedelta(days=1):
            raise ValueError("Expense date cannot be in the future")
        if payload.tax_amount is not None and payload.tax_amount > payload.amount:
            raise ValueError("Tax cannot exceed total amount")
        if pycountry.currencies.get(alpha_3=payload.currency) is None:
            raise ValueError("Currency must be a valid ISO 4217 code")
        if payload.category not in ALLOWED_CATEGORIES:
            raise ValueError("Category is not supported")
        result.vendor = payload.vendor
        result.expense_date = payload.expense_date
        result.amount = payload.amount
        result.currency = payload.currency
        result.tax_amount = payload.tax_amount
        result.category = payload.category
        result.status = "CONFIRMED"
        result.confirmed_by_employee_id = employee.id
        result.confirmed_at = datetime.now(UTC)
        expense.vendor = payload.vendor
        expense.expense_date = payload.expense_date
        expense.amount = payload.amount
        expense.currency = payload.currency
        expense.category = payload.category
        expense.status = ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.EMPLOYEE_CONFIRMED)
        self.repo.add(
            AuditEvent(
                expense_id=expense.id,
                actor_type="EMPLOYEE",
                actor_id=employee.employee_number,
                action="OCR_CONFIRMED",
                details={"ocr_result_id": result.id},
            )
        )
        self.repo.commit()
        self.repo.refresh(result)
        return result
