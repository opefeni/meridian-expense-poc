import hashlib
import json
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy.exc import IntegrityError

from app.core.auth import CurrentUser, UserRole
from app.models import AuditEvent, NetSuitePosting, NetSuitePostingAttempt
from app.netsuite import NetSuiteAdapter, NetSuiteAdapterError, NetSuitePostResult, NetSuiteStatusResult
from app.repositories.netsuite import EligiblePostingExpense, NetSuiteRepository
from app.workflow.engine import ExpenseWorkflow
from app.workflow.states import ExpenseStatus

PAYLOAD_SCHEMA_VERSION = "MERIDIAN-NETSUITE-MOCK-2"

class NetSuitePostingStatus(StrEnum):
    PENDING = "PENDING"
    POSTED = "POSTED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"
    RECONCILING = "RECONCILING"


class NetSuiteAuthorizationError(Exception):
    pass


class NetSuiteConflictError(Exception):
    pass


class NetSuiteNotFoundError(Exception):
    pass


def _json_hash(value: Mapping[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _fingerprint(payload: dict[str, object], actor: str) -> str:
    canonical = {"actor": actor, "payload": payload, "schema": PAYLOAD_SCHEMA_VERSION}
    return _json_hash(canonical)


def _run_bounded[T](call: Callable[[], T], timeout_seconds: int) -> T:
    """Bound API waiting time without blocking executor shutdown.

    Python cannot forcibly stop a running thread. Real adapters must also apply network-level
    connect/read timeouts. The worker is abandoned after timeout and uncertainty is reconciled
    through the adapter status API rather than blindly retried.
    """
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="netsuite-adapter")
    future = executor.submit(call)
    try:
        return future.result(timeout=timeout_seconds)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


class NetSuitePostingService:
    def __init__(
        self,
        repo: NetSuiteRepository,
        adapter: NetSuiteAdapter,
        timeout_seconds: int = 5,
        max_attempts: int = 2,
    ) -> None:
        self.repo = repo
        self.adapter = adapter
        self.timeout_seconds = max(1, timeout_seconds)
        self.max_attempts = max(1, max_attempts)

    @staticmethod
    def _authorize(user: CurrentUser) -> None:
        if user.role is not UserRole.ACCOUNTING_POSTER:
            raise NetSuiteAuthorizationError("Accounting poster role is required")

    @staticmethod
    def _payload(row: EligiblePostingExpense) -> dict[str, object]:
        expense, employee, gl, approval, adp_item = (
            row.expense,
            row.employee,
            row.gl,
            row.approval,
            row.adp_item,
        )
        if expense.amount is None or expense.expense_date is None or expense.category is None:
            raise NetSuiteConflictError("Expense is missing confirmed posting fields")
        return {
            "expense_id": expense.id,
            "employee_number": employee.employee_number,
            "date": expense.expense_date.isoformat(),
            "amount": format(expense.amount, ".2f"),
            "currency": expense.currency,
            "category": expense.category,
            "cost_center": employee.cost_center or "",
            "gl_code": gl.recommended_code,
            "approval_status": approval.status,
            "adp_export_item_id": adp_item.id,
        }

    def _validate_replay(
        self,
        posting: NetSuitePosting,
        expense_id: int,
        idempotency_key: str,
        user: CurrentUser,
    ) -> None:
        if posting.original_expense_id != expense_id or posting.idempotency_key != idempotency_key:
            raise NetSuiteConflictError("Idempotency key was already used for a different posting request")
        if posting.posted_by_employee_number != user.employee.employee_number:
            raise NetSuiteConflictError("Idempotency key belongs to a different accounting actor")
        expected = _fingerprint(posting.request_snapshot, user.employee.employee_number)
        if posting.request_fingerprint != expected:
            raise NetSuiteConflictError("Posting request fingerprint does not match the stored intent")

    def _attempt(
        self,
        posting: NetSuitePosting,
        operation: str,
        call: Callable[[], NetSuitePostResult | NetSuiteStatusResult],
    ) -> NetSuitePostResult | NetSuiteStatusResult:
        attempt_number = posting.attempt_count + 1
        attempt = NetSuitePostingAttempt(
            posting_id=posting.id,
            attempt_number=attempt_number,
            operation=operation,
            outcome="STARTED",
        )
        self.repo.add(attempt)
        posting.attempt_count = attempt_number
        self.repo.flush()
        try:
            result = _run_bounded(call, self.timeout_seconds)
            attempt.outcome = "POSTED" if getattr(result, "external_reference", None) else "NOT_FOUND"
            attempt.external_reference = getattr(result, "external_reference", None)
            attempt.completed_at = datetime.now(UTC)
            return result
        except FutureTimeoutError as exc:
            attempt.outcome = "UNCERTAIN"
            attempt.error_code = "NETSUITE_TIMEOUT"
            attempt.error_message = "NetSuite operation exceeded the configured wait timeout"
            attempt.completed_at = datetime.now(UTC)
            raise NetSuiteAdapterError(
                "NETSUITE_TIMEOUT",
                "NetSuite operation timed out and requires reconciliation",
                uncertain=True,
                retryable=False,
            ) from exc
        except NetSuiteAdapterError as exc:
            attempt.outcome = "UNCERTAIN" if exc.uncertain else "FAILED"
            attempt.error_code = exc.code
            attempt.error_message = str(exc)[:500]
            attempt.completed_at = datetime.now(UTC)
            raise

    def _finalize_success(
        self,
        posting: NetSuitePosting,
        external_reference: str,
        response: dict[str, object],
        user: CurrentUser,
        action: str,
    ) -> NetSuitePosting:
        posting.status = NetSuitePostingStatus.POSTED
        posting.external_reference = external_reference
        posting.response_snapshot = response
        posting.response_snapshot_hash = _json_hash(response)
        posting.error_code = None
        posting.error_message = None
        posting.completed_at = datetime.now(UTC)
        if posting.expense_id is not None:
            row = self.repo.eligible_expense(posting.expense_id)
            if row is not None and row.expense.status == ExpenseStatus.APPROVED:
                row.expense.status = ExpenseWorkflow(row.expense.status).transition_to(ExpenseStatus.POSTED)
        self.repo.add_audit(
            AuditEvent(
                expense_id=posting.expense_id,
                actor_type="ACCOUNTING",
                actor_id=user.employee.employee_number,
                action=action,
                details={
                    "posting_id": posting.id,
                    "external_reference": external_reference,
                    "request_fingerprint": posting.request_fingerprint,
                    "request_snapshot_hash": posting.request_snapshot_hash,
                    "response_snapshot_hash": posting.response_snapshot_hash,
                },
            )
        )
        self.repo.commit()
        self.repo.refresh(posting)
        return posting

    def _finalize_failure(
        self, posting: NetSuitePosting, exc: NetSuiteAdapterError, user: CurrentUser
    ) -> NetSuitePosting:
        posting.status = NetSuitePostingStatus.UNCERTAIN if exc.uncertain else NetSuitePostingStatus.FAILED
        posting.error_code = exc.code
        posting.error_message = str(exc)[:500]
        posting.completed_at = datetime.now(UTC)
        self.repo.add_audit(
            AuditEvent(
                expense_id=posting.expense_id,
                actor_type="ACCOUNTING",
                actor_id=user.employee.employee_number,
                action="NETSUITE_POST_UNCERTAIN" if exc.uncertain else "NETSUITE_POST_FAILED",
                details={"posting_id": posting.id, "error_code": exc.code, "attempt_count": posting.attempt_count},
            )
        )
        self.repo.commit()
        self.repo.refresh(posting)
        return posting

    def post(self, expense_id: int, idempotency_key: str, user: CurrentUser) -> NetSuitePosting:
        self._authorize(user)
        existing_key = self.repo.by_idempotency_key(idempotency_key)
        if existing_key is not None:
            self._validate_replay(existing_key, expense_id, idempotency_key, user)
            return existing_key
        existing_expense = self.repo.by_expense(expense_id)
        if existing_expense is not None:
            raise NetSuiteConflictError("A posting intent already exists for this expense")
        row = self.repo.eligible_expense(expense_id)
        if row is None:
            raise NetSuiteConflictError(
                "Expense must be approved with confirmed GL, approval, and payroll export evidence"
            )
        payload = self._payload(row)
        actor = user.employee.employee_number
        posting = NetSuitePosting(
            expense_id=expense_id,
            original_expense_id=expense_id,
            idempotency_key=idempotency_key,
            request_fingerprint=_fingerprint(payload, actor),
            status=NetSuitePostingStatus.PENDING,
            provider=self.adapter.name,
            adapter_version=self.adapter.version,
            payload_schema_version=PAYLOAD_SCHEMA_VERSION,
            request_snapshot=payload,
            request_snapshot_hash=_json_hash(payload),
            posted_by_employee_number=actor,
        )
        self.repo.add(posting)
        try:
            self.repo.flush()
            result = self._attempt(
                posting,
                "POST",
                lambda: self.adapter.post_journal(payload, idempotency_key),
            )
            assert isinstance(result, NetSuitePostResult)
            return self._finalize_success(
                posting, result.external_reference, result.response, user, "NETSUITE_POSTED"
            )
        except NetSuiteAdapterError as exc:
            return self._finalize_failure(posting, exc, user)
        except IntegrityError as exc:
            self.repo.rollback()
            existing = self.repo.by_idempotency_key(idempotency_key)
            if existing is not None:
                self._validate_replay(existing, expense_id, idempotency_key, user)
                return existing
            raise NetSuiteConflictError("Posting conflict") from exc

    def retry(self, expense_id: int, user: CurrentUser) -> NetSuitePosting:
        self._authorize(user)
        posting = self.repo.by_expense(expense_id)
        if posting is None:
            raise NetSuiteNotFoundError("NetSuite posting not found")
        if posting.status != NetSuitePostingStatus.FAILED:
            raise NetSuiteConflictError("Only definitively failed postings can be retried")
        if posting.posted_by_employee_number != user.employee.employee_number:
            raise NetSuiteConflictError("Only the original accounting actor may retry this posting")
        if posting.attempt_count >= self.max_attempts:
            raise NetSuiteConflictError("Maximum posting attempts have been reached")
        try:
            result = self._attempt(
                posting,
                "RETRY",
                lambda: self.adapter.post_journal(posting.request_snapshot, posting.idempotency_key),
            )
            assert isinstance(result, NetSuitePostResult)
            return self._finalize_success(
                posting, result.external_reference, result.response, user, "NETSUITE_POST_RETRIED"
            )
        except NetSuiteAdapterError as exc:
            return self._finalize_failure(posting, exc, user)

    def reconcile(self, expense_id: int, user: CurrentUser) -> NetSuitePosting:
        self._authorize(user)
        posting = self.repo.by_expense(expense_id)
        if posting is None:
            raise NetSuiteNotFoundError("NetSuite posting not found")
        if posting.status != NetSuitePostingStatus.UNCERTAIN:
            raise NetSuiteConflictError("Only uncertain postings require reconciliation")
        posting.status = NetSuitePostingStatus.RECONCILING
        try:
            result = self._attempt(
                posting,
                "RECONCILE",
                lambda: self.adapter.get_posting_status(posting.idempotency_key),
            )
            assert isinstance(result, NetSuiteStatusResult)
            posting.last_reconciled_at = datetime.now(UTC)
            if result.found and result.external_reference:
                return self._finalize_success(
                    posting,
                    result.external_reference,
                    result.response,
                    user,
                    "NETSUITE_POST_RECONCILED",
                )
            posting.status = NetSuitePostingStatus.FAILED
            posting.error_code = "NETSUITE_NOT_FOUND"
            posting.error_message = "External system did not find the uncertain posting"
            self.repo.add_audit(
                AuditEvent(
                    expense_id=posting.expense_id,
                    actor_type="ACCOUNTING",
                    actor_id=user.employee.employee_number,
                    action="NETSUITE_RECONCILIATION_NOT_FOUND",
                    details={"posting_id": posting.id},
                )
            )
            self.repo.commit()
            self.repo.refresh(posting)
            return posting
        except NetSuiteAdapterError as exc:
            posting.status = NetSuitePostingStatus.UNCERTAIN
            posting.last_reconciled_at = datetime.now(UTC)
            return self._finalize_failure(posting, exc, user)

    def get(self, expense_id: int, user: CurrentUser) -> NetSuitePosting | None:
        self._authorize(user)
        return self.repo.by_expense(expense_id)

    def get_attempts(self, expense_id: int, user: CurrentUser) -> list[NetSuitePostingAttempt]:
        self._authorize(user)
        posting = self.repo.by_expense(expense_id)
        if posting is None:
            raise NetSuiteNotFoundError("NetSuite posting not found")
        return self.repo.attempts(posting.id)
