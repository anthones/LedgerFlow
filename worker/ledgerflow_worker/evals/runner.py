"""Eval runner: executes the full extract -> retrieve -> classify pipeline over
the golden dataset (using an in-memory corpus) and produces an EvalReport."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Optional

from ..classification import build_classifier, classification_needs_review
from ..classification import prompts as cls_prompts
from ..config import Settings
from ..embeddings import build_embedding_provider
from ..extraction import Extractor
from ..extraction import prompts as ext_prompts
from ..llm import build_provider
from . import metrics
from .dataset import GoldenCase, load_dataset
from .memory_store import InMemoryCorpus


@dataclass
class EvalReport:
    label: str
    provider: str
    model: str
    extraction_prompt_version: str
    classification_prompt_version: str
    n_cases: int
    metrics: dict[str, Any]
    cases: list[metrics.CaseResult]


def run_eval(
    cases: Optional[list[GoldenCase]] = None,
    *,
    settings: Settings,
    label: str = "baseline",
) -> EvalReport:
    if cases is None:
        cases = load_dataset()

    provider = build_provider(settings)
    embeddings = build_embedding_provider(settings)
    extractor = Extractor(provider, settings)
    classifier = build_classifier(settings, provider)

    corpus = InMemoryCorpus(embeddings, top_k=settings.retrieval_top_k)
    corpus.load_knowledge()
    # Seed the corpus with every golden case as labelled history (using expected
    # fields), so similarity/approval-history retrieval has something to find.
    for case in cases:
        corpus.add_invoice(
            case.id,
            case.expected_invoice(),
            case.input_text,
            review_status=case.review_status,
            category=(case.expected_classification or {}).get("category"),
        )

    results: list[metrics.CaseResult] = []
    for case in cases:
        start = time.perf_counter()
        outcome = extractor.extract(case.input_text)
        retrieval = corpus.retrieve(case.id, outcome.data, case.input_text)
        suggestion, usage = classifier.classify(outcome.data, retrieval)
        needs_review = outcome.needs_review or classification_needs_review(
            suggestion.confidence,
            retrieval.duplicate_risk,
            settings.classification_confidence_threshold,
            suggestion.category,
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        cost = (outcome.cost_usd or 0.0) + (
            settings.estimate_cost_usd(usage.model, usage.prompt_tokens, usage.completion_tokens)
            or 0.0
        )
        results.append(
            metrics.evaluate_case(
                case, outcome.data, suggestion, needs_review, retrieval, latency_ms, cost
            )
        )

    return EvalReport(
        label=label,
        provider=provider.name,
        model=settings.llm_model,
        extraction_prompt_version=ext_prompts.PROMPT_VERSION,
        classification_prompt_version=cls_prompts.PROMPT_VERSION,
        n_cases=len(cases),
        metrics=metrics.aggregate(results),
        cases=results,
    )
