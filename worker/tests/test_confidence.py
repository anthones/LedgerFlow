from ledgerflow_worker.extraction.confidence import (
    compute_confidence,
    semantic_validation_errors,
)
from ledgerflow_worker.schemas import Invoice

HIGH = {
    "vendor": 0.95,
    "invoice_number": 0.95,
    "amount": 0.95,
    "currency": 0.95,
    "invoice_date": 0.9,
    "due_date": 0.9,
}


def _full_invoice() -> Invoice:
    return Invoice(
        vendor="ACME Supplies",
        invoice_number="INV-2026-0182",
        amount=1240.50,
        currency="EUR",
        invoice_date="2026-07-01",
        due_date="2026-08-01",
    )


def test_high_confidence_invoice_is_auto_accepted():
    overall, fields, needs_review = compute_confidence(_full_invoice(), HIGH, [], 0.75)
    assert overall >= 0.9
    assert needs_review is False
    assert set(fields) == set(HIGH)


def test_missing_required_forces_review():
    inv = Invoice(vendor="ACME")  # no invoice_number/amount/currency
    overall, _fields, needs_review = compute_confidence(inv, {}, [], 0.75)
    assert needs_review is True
    assert overall < 0.75


def test_validation_errors_force_review_even_with_high_confidence():
    errs = [{"field": "amount", "message": "amount must be positive"}]
    _overall, _fields, needs_review = compute_confidence(_full_invoice(), HIGH, errs, 0.75)
    assert needs_review is True


def test_semantic_validation_flags_bad_currency_and_amount():
    inv = Invoice(vendor="ACME", invoice_number="X", amount=1.0, currency="EURO")
    errors = semantic_validation_errors(inv)
    fields = {e["field"] for e in errors}
    assert "currency" in fields
