from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser
from app.db.session import get_db
from app.repositories.gl import GlRepository
from app.schemas.gl import GlRecommendationResponse, GlReviewRequest
from app.services.gl import GlAuthorizationError, GlConflictError, GlService

router = APIRouter(prefix="/expenses", tags=["gl"])
DbSession = Annotated[Session, Depends(get_db)]


def service(db: Session) -> GlService:
    return GlService(GlRepository(db))


@router.post("/{expense_id}/gl", response_model=GlRecommendationResponse)
def recommend_gl(expense_id: int, db: DbSession, user: AuthenticatedUser) -> GlRecommendationResponse:
    try:
        result = service(db).recommend(expense_id, user)
    except GlConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return GlRecommendationResponse.model_validate(result)


@router.get("/{expense_id}/gl", response_model=GlRecommendationResponse)
def get_gl(expense_id: int, db: DbSession, user: AuthenticatedUser) -> GlRecommendationResponse:
    result = service(db).get(expense_id, user)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="GL recommendation not found")
    return GlRecommendationResponse.model_validate(result)


@router.patch("/{expense_id}/gl/review", response_model=GlRecommendationResponse)
def review_gl(
    expense_id: int,
    payload: GlReviewRequest,
    db: DbSession,
    user: AuthenticatedUser,
) -> GlRecommendationResponse:
    try:
        result = service(db).review(expense_id, user, payload)
    except GlAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except GlConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return GlRecommendationResponse.model_validate(result)
