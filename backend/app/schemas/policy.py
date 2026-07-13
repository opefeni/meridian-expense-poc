from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class PolicyDecision(StrEnum):
    WITHIN_POLICY = "WITHIN_POLICY"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class PolicyReasonCode(StrEnum):
    WITHIN_CATEGORY_LIMIT = "WITHIN_CATEGORY_LIMIT"
    CATEGORY_LIMIT_EXCEEDED = "CATEGORY_LIMIT_EXCEEDED"
    CURRENCY_MISMATCH = "CURRENCY_MISMATCH"
    NO_APPLICABLE_POLICY = "NO_APPLICABLE_POLICY"
    NO_APPROVAL_ROUTE = "NO_APPROVAL_ROUTE"


class PolicyEvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    expense_id: int | None
    original_expense_id: int
    policy_code: str | None
    policy_version: int | None
    decision: PolicyDecision
    category: str
    expense_amount: Decimal
    currency: str
    limit_amount: Decimal | None
    variance_amount: Decimal | None
    approval_required: bool
    processing_hold: bool
    downstream_allowed: bool
    reason_codes: list[PolicyReasonCode]
    reasons: list[str]
    rule_snapshot: dict[str, object]
    snapshot_hash: str
    evaluated_at: datetime

    @model_validator(mode="after")
    def validate_decision_consistency(self) -> "PolicyEvaluationResponse":
        if self.decision == PolicyDecision.REQUIRES_APPROVAL and not self.approval_required:
            raise ValueError("REQUIRES_APPROVAL must set approval_required")
        if self.decision == PolicyDecision.MANUAL_REVIEW:
            if not self.processing_hold or self.downstream_allowed:
                raise ValueError("MANUAL_REVIEW must block downstream processing")
        if self.decision == PolicyDecision.WITHIN_POLICY:
            if self.approval_required or self.processing_hold or not self.downstream_allowed:
                raise ValueError("WITHIN_POLICY cannot require a hold or approval")
        return self
