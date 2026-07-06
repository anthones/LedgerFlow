from ledgerflow_worker.classification import (
    MockClassifier,
    classification_needs_review,
    recommend_approver,
)
from ledgerflow_worker.classification.schemas import ClassificationSuggestion
from ledgerflow_worker.retrieval import RetrievalResult


def test_vendor_rule_drives_classification():
    retrieval = RetrievalResult(
        vendor_rules=[
            {
                "title": "ACME Supplies Ltd — office supplies",
                "metadata": {"category": "Office Supplies", "cost_type": "OPEX", "recurring": False},
            }
        ]
    )
    suggestion, usage = MockClassifier().classify({"vendor": "ACME", "amount": 50.0}, retrieval)
    assert suggestion.category == "Office Supplies"
    assert suggestion.cost_type == "OPEX"
    assert suggestion.recurring is False
    assert suggestion.confidence >= 0.8
    assert usage.provider == "mock"


def test_similar_invoice_majority_when_no_rule():
    retrieval = RetrievalResult(
        similar_invoices=[
            {"category": "Cloud Infrastructure", "score": 0.9, "vendor": "AWS"},
            {"category": "Cloud Infrastructure", "score": 0.85, "vendor": "AWS"},
        ]
    )
    suggestion, _ = MockClassifier().classify({"vendor": "AWS", "amount": 100.0}, retrieval)
    assert suggestion.category == "Cloud Infrastructure"
    assert suggestion.recurring is True  # recurring vendor inferred from history


def test_weak_evidence_yields_low_confidence_default_opex():
    suggestion, _ = MockClassifier().classify({"vendor": "Nobody", "amount": 100.0}, RetrievalResult())
    assert suggestion.confidence < 0.5
    assert suggestion.cost_type == "OPEX"


def test_recommend_approver_thresholds():
    assert recommend_approver(None).startswith("Unassigned")
    assert recommend_approver(500) == "Team Lead"
    assert recommend_approver(5_000) == "Finance Manager"
    assert recommend_approver(50_000) == "CFO"


def test_needs_review_gating():
    assert classification_needs_review(0.9, "none", 0.7, "X") is False
    assert classification_needs_review(0.9, "high", 0.7, "X") is True
    assert classification_needs_review(0.5, "none", 0.7, "X") is True
    assert classification_needs_review(0.9, "none", 0.7, None) is True


def test_cost_type_normalisation():
    assert ClassificationSuggestion(cost_type="opex").cost_type == "OPEX"
    assert ClassificationSuggestion(cost_type="capex").cost_type == "CAPEX"
    assert ClassificationSuggestion(cost_type="weird").cost_type == "Other"
    assert ClassificationSuggestion(confidence=5).confidence == 1.0
