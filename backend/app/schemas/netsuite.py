from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NetSuitePostingAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    posting_id: int
    attempt_number: int
    operation: str
    outcome: str
    error_code: str | None
    error_message: str | None
    external_reference: str | None
    started_at: datetime
    completed_at: datetime | None


class NetSuitePostingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_expense_id: int
    idempotency_key: str
    request_fingerprint: str
    status: str
    provider: str
    adapter_version: str
    payload_schema_version: str
    request_snapshot: dict[str, object]
    request_snapshot_hash: str
    response_snapshot: dict[str, object]
    response_snapshot_hash: str | None
    external_reference: str | None
    attempt_count: int
    error_code: str | None
    error_message: str | None
    posted_by_employee_number: str
    created_at: datetime
    completed_at: datetime | None
    last_reconciled_at: datetime | None
