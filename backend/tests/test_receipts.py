from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.main import app
from app.models import AuditEvent, Employee, Expense
from app.repositories.receipts import ReceiptRepository
from app.storage.local import LocalReceiptStorage

IDENTITY = {"X-Employee-Number": "EMP-1001"}
OTHER_IDENTITY = {"X-Employee-Number": "EMP-1002"}


def png_bytes(width: int = 2, height: int = 2) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def pdf_bytes(*, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    if encrypted:
        writer.encrypt("secret")
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def configure_upload_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))


def upload(
    client: TestClient,
    content: bytes,
    name: str = "meal.png",
    mime: str = "image/png",
    **headers: str,
):
    request_headers = {**IDENTITY, **headers}
    return client.post("/api/v1/receipts", files={"file": (name, content, mime)}, headers=request_headers)


def test_upload_list_and_get_receipt(client, db_session, tmp_path, monkeypatch) -> None:
    configure_upload_dir(monkeypatch, tmp_path)
    response = upload(client, png_bytes(), **{"Idempotency-Key": "upload-1"})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "UPLOADED"
    assert body["retention_until"]
    assert len(list(tmp_path.iterdir())) == 1

    listed = client.get("/api/v1/receipts?limit=10&offset=0", headers=IDENTITY)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
    assert listed.json()["limit"] == 10

    detail = client.get(f"/api/v1/receipts/{body['expense_id']}", headers=IDENTITY)
    assert detail.status_code == 200
    assert detail.json()["sha256"] == body["sha256"]
    assert db_session.scalar(select(AuditEvent).where(AuditEvent.action == "RECEIPT_UPLOADED"))


def test_requires_explicit_identity(client: TestClient) -> None:
    response = client.get("/api/v1/receipts")
    assert response.status_code == 401
    assert response.json()["detail"] == "Employee identity is required"


def test_rejects_unknown_employee(client: TestClient) -> None:
    assert client.get("/api/v1/receipts", headers={"X-Employee-Number": "UNKNOWN"}).status_code == 401


def test_cors_preflight_allows_identity_and_idempotency_headers(client: TestClient) -> None:
    response = client.options(
        "/api/v1/receipts",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-employee-number,idempotency-key,content-type",
        },
    )
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-employee-number" in allowed
    assert "idempotency-key" in allowed


@pytest.mark.parametrize(
    ("name", "content", "mime", "status_code"),
    [
        ("receipt.txt", b"hello", "text/plain", 415),
        ("fake.png", b"not-an-image", "image/png", 415),
        ("empty.png", b"", "image/png", 400),
        ("wrong.png", png_bytes(), "image/jpeg", 415),
        ("broken.pdf", b"%PDF-not-valid", "application/pdf", 415),
        ("secret.pdf", pdf_bytes(encrypted=True), "application/pdf", 422),
    ],
)
def test_rejects_invalid_uploads(client, name, content, mime, status_code) -> None:
    assert upload(client, content, name, mime).status_code == status_code


def test_accepts_uppercase_extension(client, tmp_path, monkeypatch) -> None:
    configure_upload_dir(monkeypatch, tmp_path)
    assert upload(client, png_bytes(), "MEAL.PNG", "image/png").status_code == 201


def test_rejects_oversized_upload(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 8)
    assert upload(client, png_bytes()).status_code == 413


def test_rejects_invalid_filename(client: TestClient) -> None:
    response = client.post(
        "/api/v1/receipts",
        files={"file": (("x" * 256) + ".png", png_bytes(), "image/png")},
        headers=IDENTITY,
    )
    assert response.status_code == 400


def test_employee_cannot_access_another_employees_receipt(client, db_session, tmp_path, monkeypatch) -> None:
    db_session.add(
        Employee(
            employee_number="EMP-1002",
            full_name="Other User",
            email="other@example.com",
            cost_center="CC-200",
        )
    )
    db_session.commit()
    configure_upload_dir(monkeypatch, tmp_path)
    created = upload(client, png_bytes(), **{"Idempotency-Key": "owner-test"}).json()
    assert client.get(f"/api/v1/receipts/{created['expense_id']}", headers=OTHER_IDENTITY).status_code == 404
    db_session.execute(delete(Employee).where(Employee.employee_number == "EMP-1002"))
    db_session.commit()


def test_idempotency_returns_existing_receipt(client, tmp_path, monkeypatch) -> None:
    configure_upload_dir(monkeypatch, tmp_path)
    first = upload(client, png_bytes(), **{"Idempotency-Key": "same-request"})
    second = upload(client, png_bytes(), **{"Idempotency-Key": "same-request"})
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["receipt_id"] == first.json()["receipt_id"]
    assert len(list(tmp_path.iterdir())) == 1


def test_storage_is_cleaned_when_database_commit_fails(client, tmp_path, monkeypatch) -> None:
    configure_upload_dir(monkeypatch, tmp_path)

    def fail_commit(self: ReceiptRepository) -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(ReceiptRepository, "commit", fail_commit)
    with TestClient(app, raise_server_exceptions=False) as safe_client:
        response = upload(safe_client, png_bytes(), **{"Idempotency-Key": "failure-test"})
    assert response.status_code == 500
    assert list(tmp_path.iterdir()) == []


def test_local_storage_rejects_path_escape(tmp_path: Path) -> None:
    storage = LocalReceiptStorage(str(tmp_path))
    with pytest.raises(ValueError):
        storage.delete("../outside")


def test_deleting_expense_preserves_audit_event(client, db_session, tmp_path, monkeypatch) -> None:
    configure_upload_dir(monkeypatch, tmp_path)
    created = upload(client, png_bytes(), **{"Idempotency-Key": "audit-retention"}).json()
    expense_id = created["expense_id"]
    db_session.execute(delete(Expense).where(Expense.id == expense_id))
    db_session.commit()
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "RECEIPT_UPLOADED").order_by(AuditEvent.id.desc())
    )
    assert event is not None
    assert event.expense_id is None


def test_pagination_validation(client: TestClient) -> None:
    assert client.get("/api/v1/receipts?limit=101", headers=IDENTITY).status_code == 422
    assert client.get("/api/v1/receipts?offset=-1", headers=IDENTITY).status_code == 422
