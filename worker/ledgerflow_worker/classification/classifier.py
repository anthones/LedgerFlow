"""Classifiers: deterministic mock (heuristics over retrieved evidence) and an
LLM-backed classifier that reasons over the same evidence."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass
from typing import Any

from ..config import Settings
from ..jsonutil import loads_json_lenient
from ..llm.base import LLMProvider
from ..retrieval import RetrievalResult
from . import prompts
from .schemas import ClassificationSuggestion


@dataclass
class ClassifierUsage:
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0


def _meta(item: dict[str, Any]) -> dict[str, Any]:
    return item.get("metadata") or {}


class MockClassifier:
    name = "mock"

    def classify(
        self, invoice: dict[str, Any], retrieval: RetrievalResult
    ) -> tuple[ClassificationSuggestion, ClassifierUsage]:
        start = time.perf_counter()
        category: Any = None
        cost_type: Any = None
        recurring: Any = None
        confidence = 0.35
        basis: list[str] = []

        if retrieval.vendor_rules:
            rule = retrieval.vendor_rules[0]
            meta = _meta(rule)
            category = meta.get("category") or rule.get("title")
            cost_type = meta.get("cost_type")
            recurring = meta.get("recurring")
            confidence = 0.85
            basis.append(f"vendor rule '{rule.get('title')}'")
        else:
            agreeing = [
                s.get("category")
                for s in retrieval.similar_invoices
                if s.get("category") and s.get("score", 0) >= 0.8
            ]
            if agreeing:
                category = Counter(agreeing).most_common(1)[0][0]
                confidence = 0.7
                basis.append("category of similar past invoices")
            elif retrieval.policies:
                policy = retrieval.policies[0]
                meta = _meta(policy)
                category = meta.get("category")
                cost_type = meta.get("cost_type")
                recurring = meta.get("recurring")
                confidence = 0.55
                basis.append(f"policy '{policy.get('title')}'")

        if recurring is None:
            vendor = str(invoice.get("vendor") or "").lower()
            recurring = bool(
                vendor
                and any(
                    str(s.get("vendor") or "").lower() == vendor
                    for s in retrieval.similar_invoices
                )
            )
        if cost_type is None:
            cost_type = "OPEX"

        reasoning = (
            "Classified using " + (", ".join(basis) if basis else "no strong evidence (low confidence)") + "."
        )
        suggestion = ClassificationSuggestion(
            category=category,
            cost_type=cost_type,
            recurring=recurring,
            confidence=confidence,
            reasoning=reasoning,
        )
        usage = ClassifierUsage(
            provider="mock", model="mock", latency_ms=int((time.perf_counter() - start) * 1000)
        )
        return suggestion, usage


class LLMClassifier:
    def __init__(self, provider: LLMProvider, model: str):
        self._provider = provider
        self._model = model
        self.name = provider.name

    def classify(
        self, invoice: dict[str, Any], retrieval: RetrievalResult
    ) -> tuple[ClassificationSuggestion, ClassifierUsage]:
        start = time.perf_counter()
        user = prompts.build_user_prompt(invoice, retrieval.to_evidence())
        response = self._provider.complete_json(
            system=prompts.SYSTEM_PROMPT, user=user, model=self._model
        )
        latency = int((time.perf_counter() - start) * 1000)
        try:
            payload = loads_json_lenient(response.text)
            suggestion = ClassificationSuggestion.model_validate(payload)
        except Exception:  # noqa: BLE001 - any parse/validation failure -> low confidence
            suggestion = ClassificationSuggestion(
                confidence=0.3,
                reasoning="Classifier output could not be parsed; flagged for review.",
            )
        usage = ClassifierUsage(
            provider=self._provider.name,
            model=self._model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            latency_ms=latency,
        )
        return suggestion, usage


def build_classifier(settings: Settings, provider: LLMProvider):
    if (settings.llm_provider or "mock").lower() == "openai":
        return LLMClassifier(provider, settings.llm_classifier_model)
    return MockClassifier()
