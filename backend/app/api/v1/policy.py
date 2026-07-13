from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.db.session import get_db
from app.repositories.policy import PolicyRepository
from app.schemas.policy import PolicyEvaluationResponse
from app.services.policy import PolicyService

router = APIRouter(prefix="/expenses", tags=["policy"])
DbSession = Annotated[Session, Depends(get_db)]


def service(db: Session) -> PolicyService:
    return PolicyService(PolicyRepository(db))


@router.post(
    "/{expense_id}/policy",
    response_model=PolicyEvaluationResponse,
    status_code=status.HTTP_200_OK,
)
def evaluate_policy(expense_id: int, db: DbSession, user: AuthenticatedUser) -> PolicyEvaluationResponse:
    try:
        result = service(db).evaluate(expense_id, user.employee)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return PolicyEvaluationResponse.model_validate(result)


@router.get("/{expense_id}/policy", response_model=PolicyEvaluationResponse)
def get_policy(expense_id: int, db: DbSession, user: AuthenticatedUser) -> PolicyEvaluationResponse:
    result = service(db).get(expense_id, user.employee)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy evaluation not found")
    return PolicyEvaluationResponse.model_validate(result)
