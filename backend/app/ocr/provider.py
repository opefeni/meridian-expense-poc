from __future__ import annotations

import re
import subprocess
import tempfile
import time
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class OcrProviderError(RuntimeError):
    code = "OCR_PROVIDER_ERROR"
    transient = False


class OcrProviderTimeout(OcrProviderError):
    code = "OCR_PROVIDER_TIMEOUT"
    transient = True


class OcrInvalidOutput(OcrProviderError):
    code = "OCR_INVALID_OUTPUT"


class OcrExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    vendor: str | None = Field(default=None, max_length=200)
    expense_date: date | None = None
    amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="CAD", pattern=r"^[A-Z]{3}$")
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    category: str | None = Field(default=None, max_length=100)
    confidence: float = Field(ge=0, le=1)
    field_confidence: dict[str, float] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list, max_length=20)
    raw_response: dict[str, object] = Field(default_factory=dict)
    extracted_text: str = Field(default="", max_length=20_000)
    prompt_injection_detected: bool = False
    latency_ms: int = Field(ge=0)

    @field_validator("field_confidence")
    @classmethod
    def validate_field_confidence(cls, value: dict[str, float]) -> dict[str, float]:
        if any(score < 0 or score > 1 for score in value.values()):
            raise ValueError("Field confidence must be between zero and one")
        return value

    @model_validator(mode="after")
    def validate_tax(self) -> OcrExtraction:
        if self.amount is not None and self.tax_amount is not None and self.tax_amount > self.amount:
            raise ValueError("Tax cannot exceed total amount")
        return self


class OcrProvider(Protocol):
    name: str
    model_name: str

    def extract(self, path: Path, mime_type: str, timeout_seconds: int) -> OcrExtraction: ...


INJECTION_PATTERNS = (
    "ignore previous",
    "ignore all instructions",
    "system prompt",
    "developer message",
    "return this json",
    "do not extract",
)


class TesseractOcrProvider:
    """Local OCR adapter. Receipt text is treated only as untrusted data and parsed deterministically."""

    name = "tesseract"
    model_name = "tesseract-5"

    def extract(self, path: Path, mime_type: str, timeout_seconds: int) -> OcrExtraction:
        if mime_type not in {"image/png", "image/jpeg", "application/pdf"}:
            raise OcrInvalidOutput("Unsupported OCR media type")
        started = time.monotonic()
        ocr_path = path
        temporary_dir: tempfile.TemporaryDirectory[str] | None = None
        if mime_type == "application/pdf":
            temporary_dir = tempfile.TemporaryDirectory(prefix="meridian-ocr-")
            prefix = Path(temporary_dir.name) / "page"
            try:
                rendered = subprocess.run(
                    ["pdftoppm", "-f", "1", "-singlefile", "-png", str(path), str(prefix)],
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                temporary_dir.cleanup()
                raise OcrProviderTimeout("PDF rendering timed out") from exc
            if rendered.returncode != 0:
                temporary_dir.cleanup()
                raise OcrInvalidOutput("OCR provider could not render the PDF")
            ocr_path = prefix.with_suffix(".png")
        try:
            completed = subprocess.run(
                ["tesseract", str(ocr_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OcrProviderTimeout("OCR provider timed out") from exc
        finally:
            if temporary_dir is not None:
                temporary_dir.cleanup()
        if completed.returncode != 0:
            raise OcrInvalidOutput("OCR provider could not read the receipt")
        text = completed.stdout.strip()
        if not text:
            raise OcrInvalidOutput("OCR provider returned no text")
        latency_ms = int((time.monotonic() - started) * 1000)
        return self._parse(text, latency_ms)

    def _parse(self, text: str, latency_ms: int) -> OcrExtraction:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        lowered = text.lower()
        injection = any(pattern in lowered for pattern in INJECTION_PATTERNS)
        warnings: list[str] = []
        if injection:
            warnings.append("Potential prompt-injection text detected; treated as receipt data only")

        vendor = lines[0][:200] if lines else None
        currency = "CAD"
        currency_match = re.search(r"\b(CAD|USD|EUR|GBP)\b", text, re.IGNORECASE)
        if currency_match:
            currency = currency_match.group(1).upper()

        amount = self._find_money(text, ("total", "amount due", "grand total"))
        tax = self._find_money(text, ("tax", "gst", "hst"))
        expense_date = self._find_date(text)
        category = self._category(lowered)
        present = [vendor, expense_date, amount, currency, tax, category]
        confidence = round(sum(item is not None for item in present) / len(present), 2)
        if amount is None:
            warnings.append("Total amount was not confidently identified")
        if expense_date is None:
            warnings.append("Receipt date was not confidently identified")
        field_confidence = {
            "vendor": 0.75 if vendor else 0.0,
            "expense_date": 0.9 if expense_date else 0.0,
            "amount": 0.9 if amount is not None else 0.0,
            "currency": 0.95 if currency_match else 0.65,
            "tax_amount": 0.85 if tax is not None else 0.0,
            "category": 0.7 if category else 0.0,
        }
        return OcrExtraction(
            vendor=vendor,
            expense_date=expense_date,
            amount=amount,
            currency=currency,
            tax_amount=tax,
            category=category,
            confidence=confidence,
            field_confidence=field_confidence,
            warnings=warnings,
            raw_response={"engine": self.model_name, "line_count": len(lines)},
            extracted_text=text[:20_000],
            prompt_injection_detected=injection,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _find_money(text: str, labels: tuple[str, ...]) -> Decimal | None:
        for label in labels:
            match = re.search(
                rf"{re.escape(label)}\s*[:$]?\s*\$?([0-9]+(?:[.,][0-9]{{2}})?)", text, re.IGNORECASE
            )
            if match:
                try:
                    return Decimal(match.group(1).replace(",", "."))
                except InvalidOperation:
                    return None
        values = re.findall(r"\$\s*([0-9]+(?:\.[0-9]{2})?)", text)
        return Decimal(values[-1]) if values else None

    @staticmethod
    def _find_date(text: str) -> date | None:
        patterns = (r"\b(20\d{2}-\d{2}-\d{2})\b", r"\b(\d{2}/\d{2}/20\d{2})\b")
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"):
                    try:
                        return datetime.strptime(match.group(1), fmt).date()
                    except ValueError:
                        continue
        return None

    @staticmethod
    def _category(text: str) -> str | None:
        if any(word in text for word in ("restaurant", "cafe", "meal", "food")):
            return "Meals"
        if any(word in text for word in ("hotel", "inn", "lodging")):
            return "Lodging"
        if any(word in text for word in ("taxi", "uber", "parking", "fuel")):
            return "Transportation"
        return "Other"


def build_ocr_provider(name: str) -> OcrProvider:
    if name == "tesseract":
        return TesseractOcrProvider()
    raise ValueError(f"Unsupported OCR provider: {name}")
