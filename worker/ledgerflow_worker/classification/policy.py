"""Policy-as-code: deterministic rules that should not be left to the LLM.

Approver selection is a compliance control, so it is computed here rather than
trusted from a model. Thresholds are intentionally simple and currency-agnostic
in MVP 2 (amounts are treated as a single base currency); multi-currency
normalisation is a later concern.
"""

from __future__ import annotations

from typing import Optional

# (upper-bound-exclusive amount, approver)
APPROVER_THRESHOLDS: list[tuple[float, str]] = [
    (1_000.0, "Team Lead"),
    (10_000.0, "Finance Manager"),
]
DEFAULT_APPROVER = "CFO"


def recommend_approver(amount: Optional[float]) -> str:
    if amount is None:
        return "Unassigned (amount unknown)"
    for threshold, approver in APPROVER_THRESHOLDS:
        if amount < threshold:
            return approver
    return DEFAULT_APPROVER


def classification_needs_review(
    confidence: float,
    duplicate_risk: str,
    threshold: float,
    category: Optional[str],
) -> bool:
    return (
        confidence < threshold
        or duplicate_risk in ("medium", "high")
        or not category
    )
