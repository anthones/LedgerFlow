"""Typed schema for the LLM-produced part of a classification.

Deterministic parts (recommended_approver, duplicate risk) are computed in
code, not trusted from the model — see policy.py and retrieval.py.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

COST_TYPES = ("OPEX", "CAPEX", "COGS", "Other")


class ClassificationSuggestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category: Optional[str] = None
    cost_type: Optional[str] = None
    recurring: Optional[bool] = None
    confidence: float = 0.5
    reasoning: str = ""

    @field_validator("cost_type", mode="after")
    @classmethod
    def _normalize_cost_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        upper = v.strip().upper()
        for canonical in COST_TYPES:
            if canonical.upper() == upper:
                return canonical
        return "Other"

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp_confidence(cls, v: object) -> float:
        try:
            f = float(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0.5
        return max(0.0, min(1.0, f))
