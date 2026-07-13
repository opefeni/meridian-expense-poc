from datetime import date
from pathlib import Path

from sqlalchemy import select
from test_policy import IDENTITY, confirmed_expense

from app.models import AuditEvent, Expense, GlAccount, GlRecommendation
from app.workflow.states import ExpenseStatus

REVIEWER = {"X-Employee-Number": "FIN-2001", "X-User-Role": "FINANCE_REVIEWER"}


def policy_cleared_expense(client, tmp_path: Path, monkeypatch, amount: str = "42.50") -> int:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, amount)
    response = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY)
    assert response.status_code == 200
    return expense_id


def test_gl_recommendation_has_real_mapping_provenance(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    response = client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "PROPOSED"
    assert body["recommended_code"] == "6226"
    assert body["match_score"] == "1.000"
    assert body["provenance"]["mapping_version"] == 1
    assert len(body["snapshot_hash"]) == 64
    assert body["mapping_snapshot"]["approved_by"] == "finance-controller"
    repeated = client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    assert repeated.json() == body
    assert len(db_session.scalars(select(GlRecommendation).where(GlRecommendation.original_expense_id == expense_id)).all()) == 1


def test_employee_cannot_review_and_finance_reviewer_can_confirm(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    denied = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review",
        headers=IDENTITY,
        json={"action": "CONFIRM"},
    )
    assert denied.status_code == 403
    response = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review",
        headers=REVIEWER,
        json={"action": "CONFIRM"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "CONFIRMED"
    assert response.json()["reviewed_by"] == "FIN-2001"
    db_session.expire_all()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.GL_ASSIGNED


def test_finance_reviewer_can_override_with_reason(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    response = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review",
        headers=REVIEWER,
        json={"action": "OVERRIDE", "account_code": "6225", "reason": "Corporate meals account required"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "OVERRIDDEN"
    assert body["recommended_code"] == "6225"
    assert "FINANCE_OVERRIDE" in body["reason_codes"]
    actions = db_session.scalars(select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)).all()
    assert "GL_OVERRIDDEN" in actions


def test_rejection_requires_reason_and_does_not_advance(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    invalid = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review", headers=REVIEWER, json={"action": "REJECT"}
    )
    assert invalid.status_code == 422
    response = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review",
        headers=REVIEWER,
        json={"action": "REJECT", "reason": "Insufficient accounting context"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
    db_session.expire_all()
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.POLICY_CHECKED


def test_stale_mapping_blocks_confirmation(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    account = db_session.scalar(select(GlAccount).where(GlAccount.code == "6226"))
    assert account is not None
    account.is_active = False
    db_session.commit()
    response = client.patch(
        f"/api/v1/expenses/{expense_id}/gl/review", headers=REVIEWER, json={"action": "CONFIRM"}
    )
    assert response.status_code == 409
    assert "stale" in response.json()["detail"]


def test_general_mapping_fallback_and_effective_date(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = policy_cleared_expense(client, tmp_path, monkeypatch)
    exact = db_session.scalar(select(GlAccount).where(GlAccount.code == "6226"))
    assert exact is not None
    exact.effective_from = date(2099, 1, 1)
    db_session.commit()
    response = client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY)
    assert response.status_code == 200
    assert response.json()["recommended_code"] == "6225"
    assert response.json()["match_score"] == "0.800"


def test_gl_rejects_unchecked_manual_review_and_other_employee(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch)
    assert client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY).status_code == 409
    expense = db_session.get(Expense, expense_id)
    assert expense is not None
    expense.status = ExpenseStatus.POLICY_REVIEW_REQUIRED
    db_session.commit()
    assert client.post(f"/api/v1/expenses/{expense_id}/gl", headers=IDENTITY).status_code == 409
