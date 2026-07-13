from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import Expense, Receipt
from app.repositories.receipts import ReceiptRepository
from app.schemas.receipts import ReceiptListResponse, ReceiptResponse
from app.security.malware import PocMalwareScanner
from app.services.receipts import ReceiptService
from app.services.upload_validation import validate_receipt
from app.storage.local import LocalReceiptStorage

router = APIRouter(prefix="/receipts", tags=["receipts"])
DbSession = Annotated[Session, Depends(get_db)]


def build_service(db: Session, settings: Settings) -> ReceiptService:
    return ReceiptService(
        ReceiptRepository(db),
        LocalReceiptStorage(settings.upload_dir),
        settings,
        PocMalwareScanner(),
    )


def to_response(expense: Expense, receipt: Receipt) -> ReceiptResponse:
    return ReceiptResponse(
        expense_id=expense.id,
        receipt_id=receipt.id,
        original_filename=receipt.original_filename,
        mime_type=receipt.mime_type,
        size_bytes=receipt.size_bytes,
        sha256=receipt.sha256,
        status=expense.status.value,
        created_at=receipt.created_at,
        retention_until=receipt.retention_until,
    )


@router.post("", response_model=ReceiptResponse, status_code=status.HTTP_201_CREATED)
async def upload_receipt(
    db: DbSession,
    user: AuthenticatedUser,
    file: Annotated[UploadFile, File(...)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=100)] = None,
) -> ReceiptResponse:
    settings = get_settings()
    validated = await validate_receipt(file, settings)
    expense, receipt = build_service(db, settings).ingest(user.employee, validated, idempotency_key)
    return to_response(expense, receipt)


@router.get("", response_model=ReceiptListResponse)
def list_receipts(
    db: DbSession,
    user: AuthenticatedUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReceiptListResponse:
    items, total = build_service(db, get_settings()).list_for_employee(
        user.employee, limit=limit, offset=offset
    )
    return ReceiptListResponse(
        items=[to_response(expense, receipt) for expense, receipt in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{expense_id}", response_model=ReceiptResponse)
def get_receipt(
    expense_id: int,
    db: DbSession,
    user: AuthenticatedUser,
) -> ReceiptResponse:
    item = build_service(db, get_settings()).get_for_employee(expense_id, user.employee)
    if item is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return to_response(*item)
