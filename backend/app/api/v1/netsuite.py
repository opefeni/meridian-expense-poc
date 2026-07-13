from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.core.config import get_settings
from app.db.session import get_db
from app.netsuite import build_netsuite_adapter
from app.repositories.netsuite import NetSuiteRepository
from app.schemas.netsuite import NetSuitePostingAttemptResponse, NetSuitePostingResponse
from app.services.netsuite import (
    NetSuiteAuthorizationError,
    NetSuiteConflictError,
    NetSuiteNotFoundError,
    NetSuitePostingService,
)

router = APIRouter(prefix="/expenses", tags=["netsuite"])
DbSession = Annotated[Session, Depends(get_db)]


def service(db: Session) -> NetSuitePostingService:
    settings = get_settings()
    return NetSuitePostingService(
        NetSuiteRepository(db),
        build_netsuite_adapter(settings.netsuite_provider),
        timeout_seconds=settings.netsuite_timeout_seconds,
        max_attempts=settings.netsuite_max_attempts,
    )


def _translate(exc: Exception) -> HTTPException:
    if isinstance(exc, NetSuiteAuthorizationError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, NetSuiteNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=409, detail=str(exc))


@router.post("/{expense_id}/netsuite/post", response_model=NetSuitePostingResponse, status_code=status.HTTP_201_CREATED)
def post_expense(
    expense_id: int,
    db: DbSession,
    user: AuthenticatedUser,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> NetSuitePostingResponse:
    if not idempotency_key or not (6 <= len(idempotency_key) <= 120):
        raise HTTPException(status_code=400, detail="A valid Idempotency-Key header is required")
    try:
        result = service(db).post(expense_id, idempotency_key, user)
    except (NetSuiteAuthorizationError, NetSuiteConflictError, NetSuiteNotFoundError) as exc:
        raise _translate(exc) from exc
    return NetSuitePostingResponse.model_validate(result)


@router.post("/{expense_id}/netsuite/retry", response_model=NetSuitePostingResponse)
def retry_posting(expense_id: int, db: DbSession, user: AuthenticatedUser) -> NetSuitePostingResponse:
    try:
        result = service(db).retry(expense_id, user)
    except (NetSuiteAuthorizationError, NetSuiteConflictError, NetSuiteNotFoundError) as exc:
        raise _translate(exc) from exc
    return NetSuitePostingResponse.model_validate(result)


@router.post("/{expense_id}/netsuite/reconcile", response_model=NetSuitePostingResponse)
def reconcile_posting(expense_id: int, db: DbSession, user: AuthenticatedUser) -> NetSuitePostingResponse:
    try:
        result = service(db).reconcile(expense_id, user)
    except (NetSuiteAuthorizationError, NetSuiteConflictError, NetSuiteNotFoundError) as exc:
        raise _translate(exc) from exc
    return NetSuitePostingResponse.model_validate(result)


@router.get("/{expense_id}/netsuite/posting", response_model=NetSuitePostingResponse)
def get_posting(expense_id: int, db: DbSession, user: AuthenticatedUser) -> NetSuitePostingResponse:
    try:
        result = service(db).get(expense_id, user)
    except (NetSuiteAuthorizationError, NetSuiteConflictError, NetSuiteNotFoundError) as exc:
        raise _translate(exc) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="NetSuite posting not found")
    return NetSuitePostingResponse.model_validate(result)


@router.get("/{expense_id}/netsuite/attempts", response_model=list[NetSuitePostingAttemptResponse])
def get_attempts(expense_id: int, db: DbSession, user: AuthenticatedUser) -> list[NetSuitePostingAttemptResponse]:
    try:
        values = service(db).get_attempts(expense_id, user)
    except (NetSuiteAuthorizationError, NetSuiteConflictError, NetSuiteNotFoundError) as exc:
        raise _translate(exc) from exc
    return [NetSuitePostingAttemptResponse.model_validate(value) for value in values]
