from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    expense_id: int
    receipt_id: int
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    status: str
    created_at: datetime
    retention_until: datetime


class ReceiptListResponse(BaseModel):
    items: list[ReceiptResponse]
    total: int
    limit: int
    offset: int
