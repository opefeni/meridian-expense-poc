from sqlalchemy import select
from test_gl import IDENTITY, REVIEWER, policy_cleared_expense

from app.models import ApprovalRequest, AuditEvent, Expense
from app.workflow.states import ExpenseStatus

APPROVER = {"X-Employee-Number": "MGR-3001", "X-User-Role": "APPROVER"}


def gl_assigned_expense(client, tmp_path, monkeypatch, amount: str = "90.00") -> int:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch, amount)
    assert client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY).status_code == 200
    assert client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review", headers=REVIEWER, json={"action": "CONFIRM"}
    ).status_code == 200
    return expense_id


def test_routes_to_distinct_manager_and_manager_approves(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = gl_assigned_expense(client, tmp_path, monkeypatch)
    response = client.post(f"/api/v1/expenses/{expense_id}/approval", headers=IDENTITY)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PENDING"
    assert body["approver_employee_number"] == "MGR-3001"
    assert body["route_code"] == "EMPLOYEE_MANAGER"
    denied = client.patch(
        f"/api/v1/expenses/{expense_id}/approval/decision", headers=IDENTITY, json={"action": "APPROVE"}
    )
    assert denied.status_code == 403
    approved = client.patch(
        f"/api/v1/expenses/{expense_id}/approval/decision", headers=APPROVER, json={"action": "APPROVE"}
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    db_session.expire_all()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.APPROVED
    actions = db_session.scalars(select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)).all()
    assert "APPROVAL_ROUTED" in actions and "APPROVAL_APPROVED" in actions


def test_manager_rejection_requires_reason(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = gl_assigned_expense(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/approval", headers=IDENTITY)
    invalid = client.patch(
        f"/api/v1/expenses/{expense_id}/approval/decision", headers=APPROVER, json={"action": "REJECT"}
    )
    assert invalid.status_code == 422
    rejected = client.patch(
        f"/api/v1/expenses/{expense_id}/approval/decision",
        headers=APPROVER,
        json={"action": "REJECT", "reason": "Receipt is not sufficiently documented"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    db_session.expire_all()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.REJECTED


def test_within_policy_auto_approves_and_is_idempotent(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = gl_assigned_expense(client, tmp_path, monkeypatch, "42.50")
    first = client.post(f"/api/v1/expenses/{expense_id}/approval", headers=IDENTITY)
    assert first.status_code == 200
    assert first.json()["status"] == "AUTO_APPROVED"
    second = client.post(f"/api/v1/expenses/{expense_id}/approval", headers=IDENTITY)
    assert second.json() == first.json()
    db_session.expire_all()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.APPROVED
    assert len(db_session.scalars(select(ApprovalRequest).where(ApprovalRequest.original_expense_id == expense_id)).all()) == 1
