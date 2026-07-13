from datetime import date
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.models import AuditEvent, Employee, Expense, PolicyEvaluation, PolicyRule
from app.repositories.policy import PolicyRepository
from app.services.policy import PolicyService
from app.workflow.engine import ExpenseWorkflow, InvalidStateTransition
from app.workflow.states import ExpenseStatus

IDENTITY = {"X-Employee-Number": "EMP-1001"}


def receipt_png(total: str) -> bytes:
    image = Image.new("RGB", (1200, 600), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
    lines = ["MERIDIAN CAFE", "2026-07-12", "GST 2.50", f"TOTAL ${total}", "CAD", "Restaurant meal"]
    for index, line in enumerate(lines):
        draw.text((50, 40 + index * 80), line, fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def confirmed_expense(client, tmp_path: Path, monkeypatch, amount: str = "42.50") -> int:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    upload = client.post(
        "/api/v1/receipts",
        files={"file": ("meal.png", receipt_png(amount), "image/png")},
        headers={**IDENTITY, "Idempotency-Key": f"policy-{uuid4()}"},
    )
    expense_id = int(upload.json()["expense_id"])
    assert client.post(f"/api/v1/expenses/{expense_id}/ocr", headers=IDENTITY).status_code == 202
    confirmation = client.patch(
        f"/api/v1/expenses/{expense_id}/ocr/confirm",
        headers=IDENTITY,
        json={
            "vendor": "Meridian Cafe",
            "expense_date": "2026-07-12",
            "amount": amount,
            "currency": "CAD",
            "tax_amount": "2.50",
            "category": "Meals",
        },
    )
    assert confirmation.status_code == 200
    return expense_id


def test_within_policy_is_explainable_versioned_and_idempotent(
    client, db_session, tmp_path, monkeypatch
) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "42.50")
    response = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY)
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "WITHIN_POLICY"
    assert body["limit_amount"] == "75.00"
    assert body["variance_amount"] == "0.00"
    assert body["approval_required"] is False
    assert body["processing_hold"] is False
    assert body["downstream_allowed"] is True
    assert body["reason_codes"] == ["WITHIN_CATEGORY_LIMIT"]
    assert body["policy_code"] == "EXP-MEALS"
    assert body["policy_version"] == 1
    assert len(body["snapshot_hash"]) == 64

    repeated = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY)
    assert repeated.status_code == 200
    assert repeated.json() == body

    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.POLICY_CHECKED
    actions = db_session.scalars(select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)).all()
    assert actions.count("POLICY_EVALUATED") == 1


def test_amount_equal_to_limit_is_within_policy(client, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "75.00")
    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "WITHIN_POLICY"
    assert body["variance_amount"] == "0.00"


def test_over_limit_requires_approval_consistently(client, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "90.00")
    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "REQUIRES_APPROVAL"
    assert body["variance_amount"] == "15.00"
    assert body["approval_required"] is True
    assert body["processing_hold"] is False
    assert body["downstream_allowed"] is True
    assert body["reason_codes"] == ["CATEGORY_LIMIT_EXCEEDED"]


def test_no_approval_route_creates_enforced_manual_hold(client, db_session, tmp_path, monkeypatch) -> None:
    rule = db_session.scalar(select(PolicyRule).where(PolicyRule.policy_code == "EXP-MEALS"))
    assert rule is not None
    rule.approval_required_above_limit = False
    db_session.commit()
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "90.00")
    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "MANUAL_REVIEW"
    assert body["approval_required"] is False
    assert body["processing_hold"] is True
    assert body["downstream_allowed"] is False
    assert "NO_APPROVAL_ROUTE" in body["reason_codes"]
    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.POLICY_REVIEW_REQUIRED
    with pytest.raises(InvalidStateTransition):
        ExpenseWorkflow(expense.status).transition_to(ExpenseStatus.GL_ASSIGNED)


def test_missing_rule_creates_manual_hold(client, db_session, tmp_path, monkeypatch) -> None:
    db_session.execute(delete(PolicyRule).where(PolicyRule.policy_code == "EXP-MEALS"))
    db_session.commit()
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "40.00")
    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "MANUAL_REVIEW"
    assert body["reason_codes"] == ["NO_APPLICABLE_POLICY"]
    assert body["processing_hold"] is True


def test_currency_mismatch_routes_to_manual_review(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "40.00")
    expense = db_session.get(Expense, expense_id)
    assert expense is not None
    expense.currency = "USD"
    db_session.commit()

    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "MANUAL_REVIEW"
    assert body["approval_required"] is False
    assert body["processing_hold"] is True
    assert body["downstream_allowed"] is False
    assert body["reason_codes"] == ["CURRENCY_MISMATCH"]
    db_session.expire_all()
    assert db_session.get(Expense, expense_id).status == ExpenseStatus.POLICY_REVIEW_REQUIRED


def test_effective_dated_cost_center_rule_has_precedence(client, db_session, tmp_path, monkeypatch) -> None:
    db_session.add(
        PolicyRule(
            policy_code="EXP-MEALS-CC4100",
            version=1,
            category="Meals",
            limit_amount="100.00",
            currency="CAD",
            approval_required_above_limit=True,
            effective_from=date(2026, 1, 1),
            jurisdiction="CA-AB",
            employee_group="ALL",
            cost_center="CC-4100",
            created_by="policy-admin",
            approved_by="finance-controller",
        )
    )
    db_session.commit()
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "90.00")
    body = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert body["decision"] == "WITHIN_POLICY"
    assert body["policy_code"] == "EXP-MEALS-CC4100"
    assert body["limit_amount"] == "100.00"


def test_rule_snapshot_remains_immutable_after_rule_change(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "40.00")
    original = client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    rule = db_session.scalar(select(PolicyRule).where(PolicyRule.policy_code == "EXP-MEALS"))
    assert rule is not None
    rule.limit_amount = "10.00"
    db_session.commit()
    fetched = client.get(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).json()
    assert fetched["rule_snapshot"] == original["rule_snapshot"]
    assert fetched["snapshot_hash"] == original["snapshot_hash"]


def test_evaluation_and_audit_survive_expense_deletion(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = confirmed_expense(client, tmp_path, monkeypatch, "40.00")
    client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY)
    db_session.execute(delete(Expense).where(Expense.id == expense_id))
    db_session.commit()
    evaluation = db_session.scalar(
        select(PolicyEvaluation).where(PolicyEvaluation.original_expense_id == expense_id)
    )
    assert evaluation is not None
    assert evaluation.expense_id is None
    audit = db_session.scalar(select(AuditEvent).where(AuditEvent.action == "POLICY_EVALUATED"))
    assert audit is not None


def test_policy_requires_confirmed_owned_expense(client, db_session, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    upload = client.post(
        "/api/v1/receipts",
        files={"file": ("meal.png", receipt_png("10.00"), "image/png")},
        headers={**IDENTITY, "Idempotency-Key": f"policy-{uuid4()}"},
    )
    expense_id = int(upload.json()["expense_id"])
    assert client.post(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).status_code == 409
    assert client.get(f"/api/v1/expenses/{expense_id}/policy", headers=IDENTITY).status_code == 404

    other = Employee(
        employee_number="EMP-2002",
        full_name="Other Employee",
        email="other@meridian.example",
        cost_center="CC-9999",
    )
    db_session.add(other)
    db_session.commit()
    assert (
        client.post(
            f"/api/v1/expenses/{expense_id}/policy",
            headers={"X-Employee-Number": "EMP-2002"},
        ).status_code
        == 404
    )


def test_unrelated_integrity_error_is_not_hidden(db_session, monkeypatch) -> None:
    employee = db_session.scalar(select(Employee).where(Employee.employee_number == "EMP-1001"))
    assert employee is not None
    expense = Expense(
        employee_id=employee.id,
        vendor="Cafe",
        expense_date=date(2026, 7, 12),
        amount=__import__("decimal").Decimal("40.00"),
        currency="CAD",
        category="Meals",
        status=ExpenseStatus.EMPLOYEE_CONFIRMED,
    )
    db_session.add(expense)
    db_session.commit()
    repo = PolicyRepository(db_session)
    service = PolicyService(repo)

    def fail_commit() -> None:
        raise IntegrityError("insert", {}, Exception("not a duplicate"))

    monkeypatch.setattr(repo, "commit", fail_commit)
    with pytest.raises(IntegrityError):
        service.evaluate(expense.id, employee)
