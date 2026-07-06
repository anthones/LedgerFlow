"""Confidence scoring.

We never trust a single model-reported number. The stored confidence blends:
  * the model's self-reported per-field confidence, with
  * whether the field actually validated / is present, weighted by how much
    each field matters for an invoice.
`needs_review` is then decided from the overall score plus hard signals
(missing required fields, validation errors, malformed currency).
"""

from __future__ import annotations

from typing import Any

from ..schemas import Invoice

# How much each field contributes to the overall score.
FIELD_WEIGHTS: dict[str, float] = {
    "vendor": 0.20,
    "invoice_number": 0.20,
    "amount": 0.30,
    "currency": 0.10,
    "invoice_date": 0.10,
    "due_date": 0.10,
}


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def compute_confidence(
    invoice: Invoice,
    model_field_confidences: dict[str, Any] | None,
    validation_errors: list[dict[str, Any]],
    threshold: float,
) -> tuple[float, dict[str, float], bool]:
    reported = model_field_confidences or {}
    field_confidences: dict[str, float] = {}

    for field, weight in FIELD_WEIGHTS.items():
        value = getattr(invoice, field, None)
        if value in (None, ""):
            conf = 0.0
        else:
            raw = reported.get(field)
            try:
                conf = _clamp(float(raw)) if raw is not None else 0.5
            except (TypeError, ValueError):
                conf = 0.5
        field_confidences[field] = round(conf, 3)

    overall = sum(FIELD_WEIGHTS[f] * c for f, c in field_confidences.items())

    # Hard signals.
    missing_required = invoice.missing_required()
    currency_bad = bool(invoice.currency) and len(invoice.currency) != 3

    if validation_errors:
        overall *= 0.85
    if currency_bad:
        overall *= 0.9

    overall = round(_clamp(overall), 3)

    needs_review = (
        overall < threshold
        or bool(missing_required)
        or bool(validation_errors)
        or currency_bad
    )
    return overall, field_confidences, needs_review


def semantic_validation_errors(invoice: Invoice) -> list[dict[str, str]]:
    """Business-rule checks beyond Pydantic's structural validation."""
    errors: list[dict[str, str]] = []
    for field in invoice.missing_required():
        errors.append({"field": field, "message": "required field is missing"})
    if invoice.currency and len(invoice.currency) != 3:
        errors.append(
            {"field": "currency", "message": f"expected 3-letter code, got {invoice.currency!r}"}
        )
    if invoice.amount is not None and invoice.amount <= 0:
        errors.append({"field": "amount", "message": "amount must be positive"})
    return errors
