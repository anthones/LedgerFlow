"""Evaluation metrics.

Computes, per case and in aggregate:
  * field extraction accuracy (overall + per field)
  * classification accuracy (category, cost type)
  * hallucinated field rate
  * needs-review precision / recall / f1
  * retrieval relevance
  * average cost & latency per document
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

FIELDS = ("vendor", "invoice_number", "amount", "currency", "invoice_date", "due_date")


def _norm(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        return v.strip().lower()
    return v


def field_matches(name: str, predicted: Any, expected: Any) -> bool:
    if name == "amount":
        if predicted is None and expected is None:
            return True
        if predicted is None or expected is None:
            return False
        return abs(float(predicted) - float(expected)) < 0.01
    return _norm(predicted) == _norm(expected)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


@dataclass
class CaseResult:
    case_id: str
    field_results: dict[str, bool]
    field_accuracy: float
    predicted_field_count: int
    hallucinated_fields: list[str]
    category_correct: Optional[bool]
    cost_type_correct: Optional[bool]
    predicted_needs_review: bool
    should_review: bool
    retrieval_hit: Optional[bool]
    latency_ms: int
    cost_usd: float

    def to_row(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "field_accuracy": self.field_accuracy,
            "category_correct": self.category_correct,
            "cost_type_correct": self.cost_type_correct,
            "hallucinated_count": len(self.hallucinated_fields),
            "predicted_needs_review": self.predicted_needs_review,
            "should_review": self.should_review,
            "retrieval_hit": self.retrieval_hit,
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "details": {
                "field_results": self.field_results,
                "hallucinated_fields": self.hallucinated_fields,
            },
        }


def evaluate_case(
    case: Any,
    invoice: dict[str, Any],
    suggestion: Any,
    predicted_needs_review: bool,
    retrieval: Any,
    latency_ms: int,
    cost_usd: float,
) -> CaseResult:
    expected = case.expected or {}

    field_results = {
        f: field_matches(f, invoice.get(f), expected.get(f)) for f in FIELDS if f in expected
    }
    field_accuracy = _mean([1.0 if v else 0.0 for v in field_results.values()]) if field_results else 1.0

    predicted_field_count = sum(1 for f in FIELDS if invoice.get(f) not in (None, ""))
    hallucinated: list[str] = []
    for f in FIELDS:
        pred = invoice.get(f)
        if pred in (None, ""):
            continue
        expected_present = f in expected and expected.get(f) not in (None, "")
        if not expected_present and str(pred).lower() not in case.input_text.lower():
            hallucinated.append(f)

    exp_cls = case.expected_classification or {}
    category_correct = (
        _norm(suggestion.category) == _norm(exp_cls.get("category"))
        if exp_cls.get("category")
        else None
    )
    cost_type_correct = (
        _norm(suggestion.cost_type) == _norm(exp_cls.get("cost_type"))
        if exp_cls.get("cost_type")
        else None
    )

    field_error = any(not v for v in field_results.values())
    cls_error = (category_correct is False) or (cost_type_correct is False)
    should_review = bool(field_error or cls_error or case.expected_needs_review is True)

    retrieval_hit: Optional[bool] = None
    if case.expected_vendor_rule_vendor:
        retrieval_hit = any(
            _norm(r.get("vendor")) == _norm(case.expected_vendor_rule_vendor)
            for r in retrieval.vendor_rules
        )
    elif case.expected_policy_title:
        top_titles = [_norm(p.get("title")) for p in retrieval.policies[:3]]
        retrieval_hit = _norm(case.expected_policy_title) in top_titles

    return CaseResult(
        case_id=case.id,
        field_results=field_results,
        field_accuracy=field_accuracy,
        predicted_field_count=predicted_field_count,
        hallucinated_fields=hallucinated,
        category_correct=category_correct,
        cost_type_correct=cost_type_correct,
        predicted_needs_review=predicted_needs_review,
        should_review=should_review,
        retrieval_hit=retrieval_hit,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
    )


def aggregate(cases: list[CaseResult]) -> dict[str, Any]:
    n = len(cases)
    field_accuracy = _mean([c.field_accuracy for c in cases])

    per_field: dict[str, float] = {}
    for f in FIELDS:
        vals = [1.0 if c.field_results[f] else 0.0 for c in cases if f in c.field_results]
        if vals:
            per_field[f] = _mean(vals)

    cat_vals = [c.category_correct for c in cases if c.category_correct is not None]
    ct_vals = [c.cost_type_correct for c in cases if c.cost_type_correct is not None]
    category_accuracy = _mean([1.0 if v else 0.0 for v in cat_vals]) if cat_vals else None
    cost_type_accuracy = _mean([1.0 if v else 0.0 for v in ct_vals]) if ct_vals else None

    total_hallucinated = sum(len(c.hallucinated_fields) for c in cases)
    total_predicted = sum(c.predicted_field_count for c in cases)
    hallucination_rate = round(total_hallucinated / total_predicted, 4) if total_predicted else 0.0

    tp = sum(1 for c in cases if c.predicted_needs_review and c.should_review)
    fp = sum(1 for c in cases if c.predicted_needs_review and not c.should_review)
    fn = sum(1 for c in cases if not c.predicted_needs_review and c.should_review)
    precision = round(tp / (tp + fp), 4) if (tp + fp) else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) else None
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if precision and recall and (precision + recall) > 0
        else None
    )

    rel_vals = [c.retrieval_hit for c in cases if c.retrieval_hit is not None]
    retrieval_relevance = _mean([1.0 if v else 0.0 for v in rel_vals]) if rel_vals else None

    return {
        "n_cases": n,
        "field_accuracy": field_accuracy,
        "per_field_accuracy": per_field,
        "category_accuracy": category_accuracy,
        "cost_type_accuracy": cost_type_accuracy,
        "hallucination_rate": hallucination_rate,
        "needs_review_precision": precision,
        "needs_review_recall": recall,
        "needs_review_f1": f1,
        "retrieval_relevance": retrieval_relevance,
        "avg_cost_usd": round(_mean([c.cost_usd for c in cases]), 6),
        "avg_latency_ms": round(_mean([float(c.latency_ms) for c in cases]), 2),
    }
