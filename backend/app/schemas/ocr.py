from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class OcrResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    expense_id: int
    status: str
    vendor: str | None
    expense_date: date | None
    amount: Decimal | None
    currency: str
    tax_amount: Decimal | None
    category: str | None
    confidence: float
    field_confidence: dict[str, float]
    warnings: list[str]
    provider: str
    model_name: str
    attempt_count: int
    error_code: str | None
    error_message: str | None
    prompt_injection_detected: bool
    latency_ms: int | None
    started_at: datetime | None
    completed_at: datetime | None
    confirmed_at: datetime | None


class OcrConfirmationRequest(BaseModel):
    vendor: str = Field(min_length=1, max_length=200)
    expense_date: date
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    category: str = Field(min_length=1, max_length=100)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        if not value.isalpha():
            raise ValueError("Currency must contain letters only")
        return value.upper()

    @model_validator(mode="after")
    def validate_tax(self) -> "OcrConfirmationRequest":
        if self.tax_amount is not None and self.tax_amount > self.amount:
            raise ValueError("Tax cannot exceed total amount")
        return self
