from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models import OcrResult
from app.ocr.provider import build_ocr_provider
from app.repositories.ocr import OcrRepository
from app.schemas.ocr import OcrConfirmationRequest, OcrResultResponse
from app.services.ocr import OcrService
from app.storage.local import LocalReceiptStorage

router = APIRouter(prefix="/expenses/{expense_id}/ocr", tags=["ocr"])
DbSession = Annotated[Session, Depends(get_db)]


def build_service(db: Session) -> OcrService:
    settings = get_settings()
    return OcrService(
        OcrRepository(db),
        LocalReceiptStorage(settings.upload_dir),
        build_ocr_provider(settings.ocr_provider),
    )


def process_ocr_job(expense_id: int) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        service = build_service(db)
        service.process(expense_id, settings.ocr_timeout_seconds, settings.ocr_max_attempts)


def to_response(result: OcrResult) -> OcrResultResponse:
    return OcrResultResponse.model_validate(result)


@router.post("", response_model=OcrResultResponse, status_code=status.HTTP_202_ACCEPTED)
def run_ocr(
    expense_id: int, background_tasks: BackgroundTasks, db: DbSession, user: AuthenticatedUser
) -> OcrResultResponse:
    try:
        result = build_service(db).enqueue(expense_id, user.employee)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    if result.status in {"PENDING", "FAILED"}:
        background_tasks.add_task(process_ocr_job, expense_id)
    return to_response(result)


@router.get("", response_model=OcrResultResponse)
def get_ocr(expense_id: int, db: DbSession, user: AuthenticatedUser) -> OcrResultResponse:
    result = build_service(db).get(expense_id, user.employee)
    if result is None:
        raise HTTPException(status_code=404, detail="OCR result not found")
    return to_response(result)


@router.patch("/confirm", response_model=OcrResultResponse)
def confirm_ocr(
    expense_id: int, payload: OcrConfirmationRequest, db: DbSession, user: AuthenticatedUser
) -> OcrResultResponse:
    try:
        result = build_service(db).confirm(expense_id, user.employee, payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="OCR result not found")
    return to_response(result)
