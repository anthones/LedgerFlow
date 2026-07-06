"""Typed invoice contract shared (conceptually) with the Next.js layer.

The Pydantic models here are the source of truth for what a *valid* extraction
looks like. The LLM output is validated against these models; anything that
does not fit is treated as a validation error (retried, then flagged for human
review) rather than silently accepted.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = "invoice.v1"

# Fields that must be present for an extraction to be considered "complete".
REQUIRED_FIELDS = ("vendor", "invoice_number", "amount", "currency")

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d.%m.%Y",
    "%d-%m-%Y",
    "%B %d, %Y",
    "%d %B %Y",
    "%Y/%m/%d",
)


def parse_date_loose(value: Any) -> Optional[date]:
    """Best-effort date parsing across common invoice formats.

    Returns None for empty/unparseable values rather than raising, so a single
    malformed date does not blow up the whole extraction.
    """
    if value in (None, "", "null"):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


class LineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str = ""
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    total: Optional[float] = None


class Invoice(BaseModel):
    """The validated business payload. `confidence` is NOT part of this model —
    confidence is computed by us and stored alongside the extraction, never
    trusted verbatim from the model."""

    model_config = ConfigDict(extra="ignore")

    vendor: Optional[str] = None
    invoice_number: Optional[str] = None
    amount: Optional[float] = Field(default=None, ge=0)
    currency: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    line_items: list[LineItem] = Field(default_factory=list)

    @field_validator("vendor", "invoice_number", "currency", mode="before")
    @classmethod
    def _blank_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and v.strip() == "":
            return None
        return v

    @field_validator("currency", mode="after")
    @classmethod
    def _normalize_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        code = v.strip().upper()
        # Keep 3-letter ISO-4217-ish codes; anything else is flagged downstream.
        return code

    @field_validator("invoice_date", "due_date", mode="before")
    @classmethod
    def _coerce_dates(cls, v: Any) -> Any:
        return parse_date_loose(v)

    def missing_required(self) -> list[str]:
        return [f for f in REQUIRED_FIELDS if getattr(self, f) in (None, "")]
