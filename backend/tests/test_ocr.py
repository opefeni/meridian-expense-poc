from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.core.config import get_settings
from app.models import AuditEvent, Expense, OcrResult
from app.workflow.states import ExpenseStatus

IDENTITY = {"X-Employee-Number": "EMP-1001"}


def receipt_png(vendor: str = "MERIDIAN CAFE", total: str = "42.50") -> bytes:
    image = Image.new("RGB", (1200, 600), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
    lines = [vendor, "2026-07-12", "GST 2.50", f"TOTAL ${total}", "CAD", "Restaurant meal"]
    for index, line in enumerate(lines):
        draw.text((50, 40 + index * 80), line, fill="black", font=font)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def create_receipt(client, tmp_path: Path, monkeypatch, *, total: str = "42.50") -> int:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    response = client.post(
        "/api/v1/receipts",
        files={"file": ("meal.png", receipt_png(total=total), "image/png")},
        headers={**IDENTITY, "Idempotency-Key": f"ocr-{uuid4()}"},
    )
    assert response.status_code == 201
    return int(response.json()["expense_id"])


def test_extract_get_and_confirm_ocr(client, db_session, tmp_path, monkeypatch) -> None:
    expense_id = create_receipt(client, tmp_path, monkeypatch)
    queued = client.post(f"/api/v1/expenses/{expense_id}/ocr", headers=IDENTITY)
    assert queued.status_code == 202
    assert queued.json()["status"] == "PENDING"

    extracted = client.get(f"/api/v1/expenses/{expense_id}/ocr", headers=IDENTITY)
    assert extracted.status_code == 200
    assert extracted.json()["status"] == "COMPLETED"
    assert extracted.json()["amount"] == "42.50"
    assert "MERIDIAN" in extracted.json()["vendor"]
    assert extracted.json()["provider"] == "tesseract"
    assert extracted.json()["latency_ms"] is not None

    repeated = client.post(f"/api/v1/expenses/{expense_id}/ocr", headers=IDENTITY)
    assert repeated.status_code == 202
    assert repeated.json()["status"] == "COMPLETED"

    confirmed = client.patch(
        f"/api/v1/expenses/{expense_id}/ocr/confirm",
        headers=IDENTITY,
        json={
            "vendor": "Corrected Merchant",
            "expense_date": "2026-07-12",
            "amount": "45.20",
            "currency": "cad",
            "tax_amount": "2.20",
            "category": "Meals",
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "CONFIRMED"

    expense = db_session.get(Expense, expense_id)
    assert expense is not None and expense.status == ExpenseStatus.EMPLOYEE_CONFIRMED
    result = db_session.scalar(select(OcrResult).where(OcrResult.expense_id == expense_id))
    assert result is not None and result.confirmed_at is not None
    actions = db_session.scalars(select(AuditEvent.action).where(AuditEvent.expense_id == expense_id)).all()
    assert "OCR_COMPLETED" in actions
    assert "OCR_CONFIRMED" in actions


def test_different_receipts_produce_different_amounts(client, tmp_path, monkeypatch) -> None:
    first = create_receipt(client, tmp_path, monkeypatch, total="15.25")
    second = create_receipt(client, tmp_path, monkeypatch, total="99.90")
    client.post(f"/api/v1/expenses/{first}/ocr", headers=IDENTITY)
    client.post(f"/api/v1/expenses/{second}/ocr", headers=IDENTITY)
    assert client.get(f"/api/v1/expenses/{first}/ocr", headers=IDENTITY).json()["amount"] == "15.25"
    assert client.get(f"/api/v1/expenses/{second}/ocr", headers=IDENTITY).json()["amount"] == "99.90"


def test_ocr_enforces_ownership_and_sequence(client, tmp_path, monkeypatch) -> None:
    expense_id = create_receipt(client, tmp_path, monkeypatch)
    assert (
        client.post(
            f"/api/v1/expenses/{expense_id}/ocr", headers={"X-Employee-Number": "UNKNOWN"}
        ).status_code
        == 401
    )
    assert client.get("/api/v1/expenses/999999/ocr", headers=IDENTITY).status_code == 404
    assert (
        client.patch(
            f"/api/v1/expenses/{expense_id}/ocr/confirm",
            headers=IDENTITY,
            json={
                "vendor": "Merchant",
                "expense_date": "2026-07-12",
                "amount": "1.00",
                "currency": "CAD",
                "category": "Meals",
            },
        ).status_code
        == 404
    )


def test_confirmation_validation(client, tmp_path, monkeypatch) -> None:
    expense_id = create_receipt(client, tmp_path, monkeypatch)
    client.post(f"/api/v1/expenses/{expense_id}/ocr", headers=IDENTITY)
    base = {
        "vendor": "Merchant",
        "expense_date": "2026-07-12",
        "amount": "10.00",
        "currency": "CAD",
        "category": "Meals",
    }
    assert (
        client.patch(
            f"/api/v1/expenses/{expense_id}/ocr/confirm",
            headers=IDENTITY,
            json={**base, "tax_amount": "11.00"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/expenses/{expense_id}/ocr/confirm", headers=IDENTITY, json={**base, "currency": "ZZZ"}
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/v1/expenses/{expense_id}/ocr/confirm",
            headers=IDENTITY,
            json={**base, "category": "Anything"},
        ).status_code
        == 409
    )
