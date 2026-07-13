import time

from sqlalchemy import select
from test_adp import PAYROLL, approved_expense
from test_gl import IDENTITY

from app.core.auth import CurrentUser, UserRole
from app.models import AuditEvent, Employee, Expense, NetSuitePosting, NetSuitePostingAttempt
from app.netsuite import NetSuiteAdapterError, NetSuitePostResult, NetSuiteStatusResult
from app.repositories.netsuite import NetSuiteRepository
from app.services.netsuite import NetSuiteConflictError, NetSuitePostingService

ACCOUNTING = {
    "X-Employee-Number": "ACC-5001",
    "X-User-Role": "ACCOUNTING_POSTER",
}


def exported_expense(client, tmp_path, monkeypatch, amount: str = "90.00") -> int:
    expense_id = approved_expense(client, tmp_path, monkeypatch, amount)
    response = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id], "batch_key": f"netsuite-prep-{expense_id}"},
    )
    assert response.status_code == 201
    return expense_id


def test_accounting_posts_exported_approved_expense(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch)
    denied = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**IDENTITY, "Idempotency-Key": f"ns-{expense_id}-v1"},
    )
    assert denied.status_code == 403

    response = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": f"ns-{expense_id}-v1"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "POSTED"
    assert body["external_reference"] == f"NS-JE-{expense_id:06d}"
    assert body["payload_schema_version"] == "MERIDIAN-NETSUITE-MOCK-2"
    assert body["request_snapshot"]["gl_code"]

    repeated = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": f"ns-{expense_id}-v1"},
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == body["id"]

    db_session.rollback()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None
    assert expense.status == "POSTED"
    posting = db_session.scalar(
        select(NetSuitePosting).where(NetSuitePosting.original_expense_id == expense_id)
    )
    assert posting is not None
    actions = db_session.scalars(
        select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)
    ).all()
    assert "NETSUITE_POSTED" in actions


def test_posting_requires_adp_export_evidence(client, tmp_path, monkeypatch) -> None:
    expense_id = approved_expense(client, tmp_path, monkeypatch, "40.00")
    response = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": f"ns-{expense_id}-missing-adp"},
    )
    assert response.status_code == 409
    assert "payroll export evidence" in response.json()["detail"]


def test_idempotency_key_is_bound_to_posting_request(client, tmp_path, monkeypatch) -> None:
    first_id = exported_expense(client, tmp_path, monkeypatch, "41.00")
    second_id = exported_expense(client, tmp_path, monkeypatch, "42.00")
    key = "shared-netsuite-key-001"
    first = client.post(
        f"/api/v1/expenses/{first_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": key},
    )
    assert first.status_code == 201
    conflict = client.post(
        f"/api/v1/expenses/{second_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": key},
    )
    assert conflict.status_code == 409
    assert "different posting request" in conflict.json()["detail"]


def test_get_posting_requires_accounting_role(client, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "43.00")
    created = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": f"ns-{expense_id}-get"},
    )
    assert created.status_code == 201
    denied = client.get(f"/api/v1/expenses/{expense_id}/netsuite/posting", headers=IDENTITY)
    assert denied.status_code == 403
    allowed = client.get(
        f"/api/v1/expenses/{expense_id}/netsuite/posting", headers=ACCOUNTING
    )
    assert allowed.status_code == 200
    assert allowed.json()["external_reference"] == created.json()["external_reference"]


def test_missing_idempotency_key_is_rejected(client, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "44.00")
    response = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers=ACCOUNTING,
    )
    assert response.status_code == 400





class FailThenSucceedAdapter:
    name = "test-netsuite"
    version = "1"
    supports_external_idempotency = True

    def __init__(self) -> None:
        self.calls = 0

    def post_journal(self, payload, idempotency_key):
        self.calls += 1
        if self.calls == 1:
            raise NetSuiteAdapterError("TEMPORARY", "temporary failure", retryable=True)
        expense_id = int(payload["expense_id"])
        return NetSuitePostResult(f"NS-JE-{expense_id:06d}", {"status": "SUCCESS"})

    def get_posting_status(self, idempotency_key):
        return NetSuiteStatusResult(False, None, {"status": "NOT_FOUND"})


class UncertainThenFoundAdapter:
    name = "test-netsuite"
    version = "1"
    supports_external_idempotency = True

    def post_journal(self, payload, idempotency_key):
        raise NetSuiteAdapterError("TIMEOUT", "unknown external outcome", uncertain=True)

    def get_posting_status(self, idempotency_key):
        return NetSuiteStatusResult(True, "NS-JE-999999", {"status": "SUCCESS"})


class SlowAdapter:
    name = "slow-netsuite"
    version = "1"
    supports_external_idempotency = True

    def post_journal(self, payload, idempotency_key):
        time.sleep(2)
        return NetSuitePostResult("NS-JE-LATE", {"status": "SUCCESS"})

    def get_posting_status(self, idempotency_key):
        return NetSuiteStatusResult(False, None, {})


def accounting_user(db_session) -> CurrentUser:
    employee = db_session.scalar(select(Employee).where(Employee.employee_number == "ACC-5001"))
    assert employee is not None
    return CurrentUser(employee=employee, role=UserRole.ACCOUNTING_POSTER)


def test_failed_posting_can_be_retried_with_attempt_history(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "45.00")
    adapter = FailThenSucceedAdapter()
    service = NetSuitePostingService(NetSuiteRepository(db_session), adapter, max_attempts=2)
    first = service.post(expense_id, f"ns-{expense_id}-retry", accounting_user(db_session))
    assert first.status == "FAILED"
    second = service.retry(expense_id, accounting_user(db_session))
    assert second.status == "POSTED"
    assert second.attempt_count == 2
    attempts = db_session.scalars(
        select(NetSuitePostingAttempt).where(NetSuitePostingAttempt.posting_id == second.id)
    ).all()
    assert [attempt.operation for attempt in attempts] == ["POST", "RETRY"]


def test_uncertain_posting_must_be_reconciled_not_retried(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "46.00")
    service = NetSuitePostingService(
        NetSuiteRepository(db_session), UncertainThenFoundAdapter(), max_attempts=3
    )
    first = service.post(expense_id, f"ns-{expense_id}-uncertain", accounting_user(db_session))
    assert first.status == "UNCERTAIN"
    try:
        service.retry(expense_id, accounting_user(db_session))
    except NetSuiteConflictError as exc:
        assert "definitively failed" in str(exc)
    else:
        raise AssertionError("uncertain posting must not be retried")
    reconciled = service.reconcile(expense_id, accounting_user(db_session))
    assert reconciled.status == "POSTED"
    assert reconciled.external_reference == "NS-JE-999999"
    assert reconciled.last_reconciled_at is not None


def test_timeout_bounds_api_wait_and_creates_uncertain_result(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "47.00")
    service = NetSuitePostingService(
        NetSuiteRepository(db_session), SlowAdapter(), timeout_seconds=1, max_attempts=1
    )
    started = time.monotonic()
    result = service.post(expense_id, f"ns-{expense_id}-timeout", accounting_user(db_session))
    elapsed = time.monotonic() - started
    assert elapsed < 1.5
    assert result.status == "UNCERTAIN"
    assert result.error_code == "NETSUITE_TIMEOUT"


def test_request_and_response_hashes_are_persisted(client, tmp_path, monkeypatch) -> None:
    expense_id = exported_expense(client, tmp_path, monkeypatch, "48.00")
    response = client.post(
        f"/api/v1/expenses/{expense_id}/netsuite/post",
        headers={**ACCOUNTING, "Idempotency-Key": f"ns-{expense_id}-hash"},
    )
    assert response.status_code == 201
    body = response.json()
    assert len(body["request_snapshot_hash"]) == 64
    assert len(body["response_snapshot_hash"]) == 64
    attempts = client.get(
        f"/api/v1/expenses/{expense_id}/netsuite/attempts", headers=ACCOUNTING
    )
    assert attempts.status_code == 200
    assert attempts.json()[0]["operation"] == "POST"
