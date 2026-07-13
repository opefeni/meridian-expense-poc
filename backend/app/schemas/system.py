from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str


class ReadinessResponse(BaseModel):
    status: str
    database: str


class WorkflowStateResponse(BaseModel):
    state: str
    allowed_next_states: list[str]


class SystemInfoResponse(BaseModel):
    name: str
    version: str
    phase: str
    workflow: list[WorkflowStateResponse]
    reference_counts: dict[str, int]
