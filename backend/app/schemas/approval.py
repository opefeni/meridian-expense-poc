from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    AUTO_APPROVED = "AUTO_APPROVED"


class ApprovalAction(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"


class ApprovalDecisionRequest(BaseModel):
    action: ApprovalAction
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_reason(self) -> "ApprovalDecisionRequest":
        if self.action is ApprovalAction.REJECT and not self.reason:
            raise ValueError("Rejection requires a reason")
        return self


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    expense_id: int | None
    original_expense_id: int
    approver_employee_number: str | None
    approver_email: str | None
    status: ApprovalStatus
    amount: Decimal
    currency: str
    route_code: str
    route_snapshot: dict[str, object]
    reason_codes: list[str]
    reasons: list[str]
    decision_reason: str | None
    requested_at: datetime
    decided_at: datetime | None
