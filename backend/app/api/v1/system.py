from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.system import HealthResponse, ReadinessResponse, SystemInfoResponse, WorkflowStateResponse
from app.services.system import SystemService
from app.workflow.engine import allowed_transitions
from app.workflow.states import ExpenseStatus

router = APIRouter(tags=["system"])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("/health/live", response_model=HealthResponse)
def liveness() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", service=settings.app_name)


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness(db: DbSession) -> ReadinessResponse:
    try:
        SystemService(db).database_ready()
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable"
        ) from exc
    return ReadinessResponse(status="ready", database="connected")


@router.get("/system/info", response_model=SystemInfoResponse)
def system_info(db: DbSession) -> SystemInfoResponse:
    settings = get_settings()
    workflow = [
        WorkflowStateResponse(
            state=item.value,
            allowed_next_states=[target.value for target in allowed_transitions(item)],
        )
        for item in ExpenseStatus
    ]
    return SystemInfoResponse(
        name=settings.app_name,
        version=settings.app_version,
        phase="Phase 8 — mock NetSuite posting and audit trail",
        workflow=workflow,
        reference_counts=SystemService(db).reference_counts(),
    )
