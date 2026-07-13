from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.db.session import get_db
from app.repositories.approval import ApprovalRepository
from app.schemas.approval import ApprovalDecisionRequest, ApprovalResponse
from app.services.approval import ApprovalAuthorizationError, ApprovalConflictError, ApprovalService

router = APIRouter(prefix="/expenses", tags=["approval"])
DbSession = Annotated[Session, Depends(get_db)]

def service(db: Session) -> ApprovalService:
    return ApprovalService(ApprovalRepository(db))

@router.post("/{expense_id}/approval", response_model=ApprovalResponse)
def route_approval(expense_id: int, db: DbSession, user: AuthenticatedUser) -> ApprovalResponse:
    try:
        result = service(db).route(expense_id, user)
    except ApprovalConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    return ApprovalResponse.model_validate(result)

@router.get("/{expense_id}/approval", response_model=ApprovalResponse)
def get_approval(expense_id: int, db: DbSession, user: AuthenticatedUser) -> ApprovalResponse:
    result = service(db).get(expense_id, user)
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return ApprovalResponse.model_validate(result)

@router.patch("/{expense_id}/approval/decision", response_model=ApprovalResponse)
def decide_approval(expense_id: int, payload: ApprovalDecisionRequest, db: DbSession, user: AuthenticatedUser) -> ApprovalResponse:
    try:
        result = service(db).decide(expense_id, user, payload)
    except ApprovalAuthorizationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ApprovalConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return ApprovalResponse.model_validate(result)
