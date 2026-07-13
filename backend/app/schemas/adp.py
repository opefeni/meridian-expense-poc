from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AdpExportCreateRequest(BaseModel):
    expense_ids: list[int] = Field(min_length=1, max_length=100)
    batch_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")


class AdpExportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    batch_key: str
    request_fingerprint: str
    status: str
    generated_by_employee_number: str
    file_name: str
    row_count: int
    total_amount: Decimal
    currency: str
    sha256: str
    schema_version: str
    download_count: int
    last_downloaded_at: datetime | None
    created_at: datetime


class AdpExportListResponse(BaseModel):
    items: list[AdpExportResponse]
    total: int


class AdpExportVerificationResponse(BaseModel):
    batch_id: int
    valid: bool
    stored_sha256: str
    computed_sha256: str
