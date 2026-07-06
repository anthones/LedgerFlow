from ledgerflow_worker.classification.schemas import ClassificationSuggestion
from ledgerflow_worker.evals.dataset import GoldenCase
from ledgerflow_worker.evals.metrics import aggregate, evaluate_case, field_matches
from ledgerflow_worker.retrieval import RetrievalResult


def test_field_matches():
    assert field_matches("amount", 100.0, 100.004) is True
    assert field_matches("amount", 100.0, 101.0) is False
    assert field_matches("amount", None, None) is True
    assert field_matches("vendor", "ACME  ", "acme") is True
    assert field_matches("currency", None, None) is True


def _perfect_result():
    case = GoldenCase(
        id="c1",
        input_text="ACME Supplies Ltd INV-1 EUR 100",
        expected={"vendor": "ACME Supplies Ltd", "invoice_number": "INV-1", "amount": 100.0, "currency": "EUR"},
        expected_classification={"category": "Office Supplies", "cost_type": "OPEX"},
        expected_vendor_rule_vendor="ACME Supplies Ltd",
    )
    invoice = {
        "vendor": "ACME Supplies Ltd", "invoice_number": "INV-1", "amount": 100.0,
        "currency": "EUR", "invoice_date": None, "due_date": None, "line_items": [],
    }
    suggestion = ClassificationSuggestion(category="Office Supplies", cost_type="OPEX", confidence=0.9)
    retrieval = RetrievalResult(vendor_rules=[{"vendor": "ACME Supplies Ltd", "title": "rule"}])
    return evaluate_case(case, invoice, suggestion, False, retrieval, 5, 0.001)


def _error_result():
    case = GoldenCase(
        id="c2",
        input_text="some text without the number",
        expected={"invoice_number": None, "amount": 50.0},
        expected_classification={},
    )
    invoice = {
        "vendor": None, "invoice_number": "FAKE-123", "amount": 999.0,
        "currency": None, "invoice_date": None, "due_date": None, "line_items": [],
    }
    suggestion = ClassificationSuggestion(confidence=0.2)
    return evaluate_case(case, invoice, suggestion, True, RetrievalResult(), 1, 0.0)


def test_perfect_case():
    res = _perfect_result()
    assert res.field_accuracy == 1.0
    assert res.category_correct is True
    assert res.cost_type_correct is True
    assert res.retrieval_hit is True
    assert res.should_review is False
    assert res.hallucinated_fields == []


def test_error_case_flags_mismatch_and_hallucination():
    res = _error_result()
    assert res.field_results["invoice_number"] is False
    assert res.field_results["amount"] is False
    assert "invoice_number" in res.hallucinated_fields
    assert res.should_review is True


def test_aggregate_reports_all_metrics():
    agg = aggregate([_perfect_result(), _error_result()])
    assert agg["n_cases"] == 2
    assert agg["field_accuracy"] == 0.5  # 1.0 and 0.0
    assert agg["category_accuracy"] == 1.0  # only the perfect case is scored
    assert agg["needs_review_precision"] == 1.0
    assert agg["needs_review_recall"] == 1.0
    assert agg["retrieval_relevance"] == 1.0
    assert 0.0 < agg["hallucination_rate"] < 1.0
