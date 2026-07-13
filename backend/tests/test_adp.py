from sqlalchemy import select
from test_approval import APPROVER, gl_assigned_expense
from test_gl import IDENTITY

from app.models import AdpExportBatch, AdpExportItem, AuditEvent

PAYROLL = {"X-Employee-Number": "PAY-4001", "X-User-Role": "PAYROLL_OPERATOR"}


def approved_expense(client, tmp_path, monkeypatch, amount: str = "90.00") -> int:
    expense_id = gl_assigned_expense(client, tmp_path, monkeypatch, amount)
    routed = client.post(f"/api/v1/expenses/{expense_id}/approval", headers=IDENTITY)
    assert routed.status_code == 200
    if routed.json()["status"] == "PENDING":
        decided = client.patch(
            f"/api/v1/expenses/{expense_id}/approval/decision",
            headers=APPROVER,
            json={"action": "APPROVE"},
        )
        assert decided.status_code == 200
    return expense_id


def test_payroll_generates_immutable_adp_batch(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = approved_expense(client, tmp_path, monkeypatch)
    denied = client.post(
        "/api/v1/adp/exports",
        headers=IDENTITY,
        json={"expense_ids": [expense_id], "batch_key": "batch-20260712-01"},
    )
    assert denied.status_code == 403
    response = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id], "batch_key": "batch-20260712-01"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["row_count"] == 1
    assert body["total_amount"] == "90.00"
    assert body["schema_version"] == "MERIDIAN-ADP-MOCK-1"
    repeated = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id], "batch_key": "batch-20260712-01"},
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == body["id"]

    download = client.get(f"/api/v1/adp/exports/{body['id']}/download", headers=PAYROLL)
    assert download.status_code == 200
    assert "employee_id,expense_id,expense_date,amount,currency,category,cost_center,gl_code" in download.text
    assert "EMP-1001" in download.text
    assert download.headers["etag"] == f'"{body["sha256"]}"'
    assert download.headers["cache-control"] == "no-store"

    db_session.rollback()
    assert db_session.scalar(select(AdpExportBatch).where(AdpExportBatch.id == body["id"])) is not None
    assert db_session.scalar(select(AdpExportItem).where(AdpExportItem.original_expense_id == expense_id)) is not None
    actions = db_session.scalars(select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)).all()
    assert "ADP_CSV_GENERATED" in actions
    assert "ADP_CSV_DOWNLOADED" in actions
    refreshed = db_session.get(AdpExportBatch, body["id"])
    assert refreshed is not None
    assert refreshed.status == "DOWNLOADED"
    assert refreshed.download_count == 1


def test_export_rejects_unapproved_and_already_exported_expenses(client, tmp_path, monkeypatch) -> None:
    unapproved = gl_assigned_expense(client, tmp_path, monkeypatch)
    denied = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [unapproved], "batch_key": "batch-unapproved-01"},
    )
    assert denied.status_code == 409

    approved = approved_expense(client, tmp_path, monkeypatch, "42.50")
    first = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [approved], "batch_key": "batch-exported-01"},
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [approved], "batch_key": "batch-exported-02"},
    )
    assert second.status_code == 409
    assert "already exported" in second.json()["detail"]


def test_payroll_lists_exports(client, tmp_path, monkeypatch) -> None:
    expense_id = approved_expense(client, tmp_path, monkeypatch, "40.00")
    client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id], "batch_key": "batch-list-0001"},
    )
    response = client.get("/api/v1/adp/exports", headers=PAYROLL)
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_batch_key_is_bound_to_canonical_request(client, tmp_path, monkeypatch) -> None:
    first_id = approved_expense(client, tmp_path, monkeypatch, "40.00")
    second_id = approved_expense(client, tmp_path, monkeypatch, "41.00")
    first = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [first_id], "batch_key": "bound-request-001"},
    )
    assert first.status_code == 201
    conflict = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [second_id], "batch_key": "bound-request-001"},
    )
    assert conflict.status_code == 409
    assert "different export request" in conflict.json()["detail"]


def test_duplicate_expense_ids_are_rejected(client, tmp_path, monkeypatch) -> None:
    expense_id = approved_expense(client, tmp_path, monkeypatch, "43.00")
    response = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id, expense_id], "batch_key": "duplicate-ids-001"},
    )
    assert response.status_code == 409
    assert "Duplicate expense IDs" in response.json()["detail"]


def test_export_hash_can_be_reverified(client, tmp_path, monkeypatch) -> None:
    expense_id = approved_expense(client, tmp_path, monkeypatch, "44.00")
    created = client.post(
        "/api/v1/adp/exports",
        headers=PAYROLL,
        json={"expense_ids": [expense_id], "batch_key": "verify-hash-001"},
    ).json()
    response = client.get(f"/api/v1/adp/exports/{created['id']}/verify", headers=PAYROLL)
    assert response.status_code == 200
    assert response.json()["valid"] is True
    assert response.json()["stored_sha256"] == created["sha256"]


def test_csv_formula_values_are_neutralized() -> None:
    from app.services.adp import _safe_csv_text

    assert _safe_csv_text("=2+2") == "'=2+2"
    assert _safe_csv_text("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert _safe_csv_text("Meals\nTravel") == "Meals Travel"
