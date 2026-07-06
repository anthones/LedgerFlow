from ledgerflow_worker.config import Settings
from ledgerflow_worker.extraction import Extractor
from ledgerflow_worker.llm.mock_provider import MockProvider

SAMPLE_INVOICE = """\
ACME Supplies Ltd
Invoice Number: INV-2026-0182
Invoice Date: 2026-07-01
Due Date: 2026-08-01
Widget A    2    100.00    200.00
Consulting  10   104.05    1040.50
Total Due: EUR 1,240.50
"""


def _extractor() -> Extractor:
    # Settings() reads env; in tests it falls back to mock/defaults.
    return Extractor(MockProvider(), Settings())


def test_mock_extracts_core_fields():
    outcome = _extractor().extract(SAMPLE_INVOICE)
    inv = outcome.invoice
    assert inv.invoice_number == "INV-2026-0182"
    assert inv.amount == 1240.50
    assert inv.currency == "EUR"
    assert str(inv.due_date) == "2026-08-01"
    assert str(inv.invoice_date) == "2026-07-01"
    assert outcome.provider == "mock"
    assert outcome.validation_errors == []
    assert 0.0 <= outcome.confidence <= 1.0
    assert outcome.latency_ms >= 0
    assert outcome.prompt_tokens > 0


def test_extraction_is_deterministic():
    a = _extractor().extract(SAMPLE_INVOICE)
    b = _extractor().extract(SAMPLE_INVOICE)
    assert a.data == b.data
    assert a.confidence == b.confidence


def test_garbage_document_is_flagged_for_review():
    outcome = _extractor().extract("this document has nothing useful in it")
    assert outcome.needs_review is True
    assert outcome.invoice.missing_required()
