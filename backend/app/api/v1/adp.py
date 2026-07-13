from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.db.session import get_db
from app.repositories.adp import AdpExportRepository
from app.schemas.adp import (
    AdpExportCreateRequest,
    AdpExportListResponse,
    AdpExportResponse,
    AdpExportVerificationResponse,
)
from app.services.adp import AdpExportAuthorizationError, AdpExportConflictError, AdpExportService

router = APIRouter(prefix="/adp/exports", tags=["adp-exports"])
DbSession = Annotated[Session, Depends(get_db)]


def service(db: Session) -> AdpExportService:
    return AdpExportService(AdpExportRepository(db))


@router.post("", response_model=AdpExportResponse, status_code=status.HTTP_201_CREATED)
def generate_export(
    payload: AdpExportCreateRequest, db: DbSession, user: AuthenticatedUser
) -> AdpExportResponse:
    try:
        result = service(db).generate(payload, user)
    except AdpExportAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AdpExportConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return AdpExportResponse.model_validate(result)


@router.get("", response_model=AdpExportListResponse)
def list_exports(
    db: DbSession,
    user: AuthenticatedUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdpExportListResponse:
    try:
        items, total = service(db).list(user, limit, offset)
    except AdpExportAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return AdpExportListResponse(
        items=[AdpExportResponse.model_validate(item) for item in items], total=total
    )


@router.get("/{batch_id}", response_model=AdpExportResponse)
def get_export(batch_id: int, db: DbSession, user: AuthenticatedUser) -> AdpExportResponse:
    try:
        result = service(db).get(batch_id, user)
    except AdpExportAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Payroll export not found")
    return AdpExportResponse.model_validate(result)


@router.get("/{batch_id}/verify", response_model=AdpExportVerificationResponse)
def verify_export(
    batch_id: int, db: DbSession, user: AuthenticatedUser
) -> AdpExportVerificationResponse:
    try:
        export_service = service(db)
        result = export_service.get(batch_id, user)
    except AdpExportAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Payroll export not found")
    valid, computed = export_service.verify(result)
    return AdpExportVerificationResponse(
        batch_id=result.id,
        valid=valid,
        stored_sha256=result.sha256,
        computed_sha256=computed,
    )


@router.get("/{batch_id}/download")
def download_export(batch_id: int, db: DbSession, user: AuthenticatedUser) -> Response:
    try:
        export_service = service(db)
        result = export_service.get(batch_id, user)
        if result is None:
            raise HTTPException(status_code=404, detail="Payroll export not found")
        export_service.record_download(result, user)
    except AdpExportAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return Response(
        content=result.csv_content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{result.file_name}"',
            "ETag": f'"{result.sha256}"',
            "Cache-Control": "no-store",
        },
    )
