from datetime import date

import pytest
from pydantic import ValidationError

from ledgerflow_worker.schemas import Invoice, parse_date_loose


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-08-01", date(2026, 8, 1)),
        ("01/08/2026", date(2026, 8, 1)),  # %d/%m/%Y -> 1 Aug
        ("08/01/2026", date(2026, 1, 8)),  # %d/%m/%Y -> 8 Jan
        ("01.08.2026", date(2026, 8, 1)),
        ("August 1, 2026", date(2026, 8, 1)),
        ("", None),
        ("not a date", None),
        (None, None),
    ],
)
def test_parse_date_loose(raw, expected):
    assert parse_date_loose(raw) == expected


def test_currency_is_normalised_uppercase():
    inv = Invoice(currency="eur")
    assert inv.currency == "EUR"


def test_blank_strings_become_none():
    inv = Invoice(vendor="   ", invoice_number="")
    assert inv.vendor is None
    assert inv.invoice_number is None


def test_missing_required_reports_all_gaps():
    inv = Invoice(vendor="ACME")
    assert set(inv.missing_required()) == {"invoice_number", "amount", "currency"}


def test_negative_amount_rejected():
    with pytest.raises(ValidationError):
        Invoice(amount=-10)


def test_full_invoice_has_no_missing_required():
    inv = Invoice(
        vendor="ACME",
        invoice_number="INV-1",
        amount=100.0,
        currency="USD",
    )
    assert inv.missing_required() == []
