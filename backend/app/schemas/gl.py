from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GlRecommendationStatus(StrEnum):
    PROPOSED = "PROPOSED"
    CONFIRMED = "CONFIRMED"
    OVERRIDDEN = "OVERRIDDEN"
    REJECTED = "REJECTED"


class GlReviewAction(StrEnum):
    CONFIRM = "CONFIRM"
    OVERRIDE = "OVERRIDE"
    REJECT = "REJECT"


class GlReasonCode(StrEnum):
    CATEGORY_ACCOUNT_MATCH = "CATEGORY_ACCOUNT_MATCH"
    COST_CENTER_OVERRIDE = "COST_CENTER_OVERRIDE"
    FINANCE_OVERRIDE = "FINANCE_OVERRIDE"
    FINANCE_REJECTED = "FINANCE_REJECTED"


class GlReviewRequest(BaseModel):
    action: GlReviewAction
    account_code: str | None = Field(default=None, min_length=1, max_length=20)
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_action(self) -> "GlReviewRequest":
        if self.action in {GlReviewAction.OVERRIDE, GlReviewAction.REJECT} and not self.reason:
            raise ValueError("Override and rejection require a reason")
        if self.action is GlReviewAction.OVERRIDE and not self.account_code:
            raise ValueError("Override requires an account code")
        if self.action is not GlReviewAction.OVERRIDE and self.account_code:
            raise ValueError("Account code is only valid for override")
        return self


class GlRecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    expense_id: int | None
    original_expense_id: int
    recommended_code: str
    recommended_name: str
    category: str
    cost_center: str
    match_score: Decimal = Field(ge=0, le=1)
    status: GlRecommendationStatus
    reason_codes: list[GlReasonCode]
    reasons: list[str]
    provenance: dict[str, object]
    mapping_snapshot: dict[str, object]
    snapshot_hash: str
    reviewed_by: str | None
    review_reason: str | None
    created_at: datetime
    reviewed_at: datetime | None
