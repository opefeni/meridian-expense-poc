import csv
import hashlib
import io
import json
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, UserRole
from app.models import AdpExportBatch, AdpExportItem, AuditEvent
from app.repositories.adp import AdpExportRepository
from app.schemas.adp import AdpExportCreateRequest

SCHEMA_VERSION = "MERIDIAN-ADP-MOCK-1"
FORMULA_PREFIXES = ("=", "+", "-", "@")


class AdpExportAuthorizationError(Exception):
    pass


class AdpExportConflictError(Exception):
    pass


def _safe_csv_text(value: object) -> object:
    if not isinstance(value, str):
        return value
    normalized = value.replace("\x00", "").replace("\r", " ").replace("\n", " ")
    if normalized.startswith(FORMULA_PREFIXES):
        return f"'{normalized}"
    return normalized


def _fingerprint(payload: AdpExportCreateRequest, user: CurrentUser) -> str:
    canonical = {
        "actor": user.employee.employee_number,
        "expense_ids": sorted(payload.expense_ids),
        "schema_version": SCHEMA_VERSION,
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class AdpExportService:
    def __init__(self, repo: AdpExportRepository) -> None:
        self.repo = repo

    def generate(self, payload: AdpExportCreateRequest, user: CurrentUser) -> AdpExportBatch:
        if user.role is not UserRole.PAYROLL_OPERATOR:
            raise AdpExportAuthorizationError("Payroll operator role is required")
        if len(set(payload.expense_ids)) != len(payload.expense_ids):
            raise AdpExportConflictError("Duplicate expense IDs are not allowed")

        request_fingerprint = _fingerprint(payload, user)
        existing = self.repo.get_batch_by_key(payload.batch_key)
        if existing is not None:
            if existing.request_fingerprint != request_fingerprint:
                raise AdpExportConflictError(
                    "Batch key was already used for a different export request"
                )
            return existing

        requested = sorted(payload.expense_ids)
        if self.repo.exported_ids(requested):
            raise AdpExportConflictError("One or more expenses were already exported")
        rows = self.repo.approved_rows(requested)
        if {row[0].id for row in rows} != set(requested):
            raise AdpExportConflictError("Expenses are missing or not approved")
        currencies = {row[0].currency for row in rows}
        if len(currencies) != 1:
            raise AdpExportConflictError("A payroll batch must contain one currency")

        output = io.StringIO(newline="")
        fields = [
            "employee_id",
            "expense_id",
            "expense_date",
            "amount",
            "currency",
            "category",
            "cost_center",
            "gl_code",
        ]
        writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        snapshots: list[dict[str, object]] = []
        total = Decimal("0.00")

        for expense, employee, gl, _approval in rows:
            if expense.amount is None or expense.expense_date is None or expense.category is None:
                raise AdpExportConflictError("Expense is missing confirmed payroll fields")
            snapshot: dict[str, object] = {
                "employee_id": _safe_csv_text(employee.employee_number),
                "expense_id": expense.id,
                "expense_date": expense.expense_date.isoformat(),
                "amount": format(expense.amount, ".2f"),
                "currency": _safe_csv_text(expense.currency),
                "category": _safe_csv_text(expense.category),
                "cost_center": _safe_csv_text(employee.cost_center or ""),
                "gl_code": _safe_csv_text(gl.recommended_code),
            }
            snapshots.append(snapshot)
            total += expense.amount
            writer.writerow(snapshot)

        content = output.getvalue()
        digest = hashlib.sha256(content.encode()).hexdigest()
        batch = AdpExportBatch(
            batch_key=payload.batch_key,
            request_fingerprint=request_fingerprint,
            generated_by_employee_id=user.employee.id,
            generated_by_employee_number=user.employee.employee_number,
            file_name=f"meridian-adp-mock-{payload.batch_key}.csv",
            row_count=len(rows),
            total_amount=total,
            currency=next(iter(currencies)),
            sha256=digest,
            csv_content=content,
            schema_version=SCHEMA_VERSION,
        )
        self.repo.add(batch)
        try:
            self.repo.flush()
            for index, ((expense, _, _, _), snapshot) in enumerate(
                zip(rows, snapshots, strict=True), start=1
            ):
                self.repo.add(
                    AdpExportItem(
                        batch_id=batch.id,
                        expense_id=expense.id,
                        original_expense_id=expense.id,
                        row_number=index,
                        snapshot=snapshot,
                    )
                )
                self.repo.add(
                    AuditEvent(
                        expense_id=expense.id,
                        actor_type="PAYROLL",
                        actor_id=user.employee.employee_number,
                        action="ADP_CSV_GENERATED",
                        details={
                            "batch_id": batch.id,
                            "sha256": digest,
                            "schema_version": SCHEMA_VERSION,
                            "request_fingerprint": request_fingerprint,
                        },
                    )
                )
            self.repo.commit()
        except IntegrityError as exc:
            self.repo.rollback()
            existing = self.repo.get_batch_by_key(payload.batch_key)
            if existing is not None and existing.request_fingerprint == request_fingerprint:
                return existing
            raise AdpExportConflictError("Export conflict") from exc
        self.repo.refresh(batch)
        return batch

    def get(self, batch_id: int, user: CurrentUser) -> AdpExportBatch | None:
        self._require_payroll(user)
        return self.repo.get_batch(batch_id)

    def list(self, user: CurrentUser, limit: int, offset: int) -> tuple[list[AdpExportBatch], int]:
        self._require_payroll(user)
        return self.repo.list_batches(limit, offset)

    def record_download(self, batch: AdpExportBatch, user: CurrentUser) -> AdpExportBatch:
        self._require_payroll(user)
        self.repo.record_download(batch, user.employee.employee_number)
        self.repo.commit()
        self.repo.refresh(batch)
        return batch

    def verify(self, batch: AdpExportBatch) -> tuple[bool, str]:
        computed = hashlib.sha256(batch.csv_content.encode()).hexdigest()
        return computed == batch.sha256, computed

    @staticmethod
    def _require_payroll(user: CurrentUser) -> None:
        if user.role is not UserRole.PAYROLL_OPERATOR:
            raise AdpExportAuthorizationError("Payroll operator role is required")
