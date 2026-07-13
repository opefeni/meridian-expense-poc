from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GlAccount(Base):
    __tablename__ = "gl_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(100), index=True)
    cost_center: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    legal_entity: Mapped[str] = mapped_column(String(50), nullable=False, default="MERIDIAN-CA")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CAD")
    mapping_version: Mapped[int] = mapped_column(nullable=False, default=1)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False, default=date(2000, 1, 1))
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False, default="system-seed")
    approved_by: Mapped[str] = mapped_column(String(100), nullable=False, default="finance-controller")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
