from ledgerflow_worker.retrieval import Retriever, build_invoice_summary


def _retriever() -> Retriever:
    # These tests exercise only the pure logic; no DB connection is used.
    return Retriever(conn=None, top_k=5)  # type: ignore[arg-type]


def test_duplicate_risk_high_on_exact_match():
    assert _retriever()._duplicate_risk({"document_id": "x"}, [], {"amount": 100.0}) == "high"


def test_duplicate_risk_medium_on_near_duplicate_same_amount():
    similar = [{"score": 0.98, "amount": 100.0}]
    assert _retriever()._duplicate_risk(None, similar, {"amount": 100.0}) == "medium"


def test_duplicate_risk_low_on_high_similarity_only():
    similar = [{"score": 0.92, "amount": 50.0}]
    assert _retriever()._duplicate_risk(None, similar, {"amount": 100.0}) == "low"


def test_duplicate_risk_none_when_dissimilar():
    similar = [{"score": 0.5, "amount": 1.0}]
    assert _retriever()._duplicate_risk(None, similar, {"amount": 100.0}) == "none"


def test_build_invoice_summary_includes_fields_and_text():
    summary = build_invoice_summary(
        {"vendor": "ACME", "amount": 100.0, "line_items": [{"description": "widget"}]},
        "raw parsed text here",
    )
    assert "ACME" in summary
    assert "widget" in summary
    assert "raw parsed text" in summary
