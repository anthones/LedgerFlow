"""Structured extraction: LLM call -> JSON parse -> schema validation ->
retry/repair -> confidence scoring. This is the auditable core of LedgerFlow.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError

from ..config import Settings
from ..jsonutil import loads_json_lenient
from ..llm.base import LLMProvider
from ..schemas import SCHEMA_VERSION, Invoice
from . import prompts
from .confidence import compute_confidence, semantic_validation_errors


@dataclass
class ExtractionOutcome:
    invoice: Invoice
    data: dict[str, Any]
    raw_output: Optional[dict[str, Any]]
    confidence: float
    field_confidences: dict[str, float]
    validation_errors: list[dict[str, Any]]
    needs_review: bool
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: Optional[float]
    attempt: int
    schema_version: str = SCHEMA_VERSION


class Extractor:
    def __init__(self, provider: LLMProvider, settings: Settings):
        self._provider = provider
        self._settings = settings

    def _model_for_attempt(self, attempt: int, total: int) -> str:
        # Escalate to the stronger model on the final attempt.
        if attempt == total and self._settings.llm_escalation_model:
            return self._settings.llm_escalation_model
        return self._settings.llm_model

    def extract(self, document_text: str) -> ExtractionOutcome:
        settings = self._settings
        total_attempts = max(1, settings.max_attempts)
        start = time.perf_counter()

        prompt_tokens = 0
        completion_tokens = 0
        last_model = settings.llm_model
        last_payload: Optional[dict[str, Any]] = None
        last_raw_text = ""
        validation_errors: list[dict[str, Any]] = []
        invoice: Optional[Invoice] = None

        user_prompt = prompts.build_user_prompt(document_text, settings.max_input_chars)

        for attempt in range(1, total_attempts + 1):
            model = self._model_for_attempt(attempt, total_attempts)
            last_model = model
            if attempt == 1:
                user = user_prompt
            else:
                error_summary = json.dumps(validation_errors) if validation_errors else "invalid JSON"
                user = prompts.build_repair_prompt(last_raw_text, error_summary)

            response = self._provider.complete_json(
                system=prompts.SYSTEM_PROMPT, user=user, model=model
            )
            prompt_tokens += response.prompt_tokens
            completion_tokens += response.completion_tokens
            last_raw_text = response.text

            # 1) Parse JSON.
            try:
                payload = loads_json_lenient(response.text)
            except (json.JSONDecodeError, ValueError):
                validation_errors = [{"field": "_root", "message": "response was not valid JSON"}]
                continue

            last_payload = payload

            # 2) Structural validation against the typed schema.
            try:
                invoice = Invoice.model_validate(payload)
            except ValidationError as exc:
                validation_errors = [
                    {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
                    for e in exc.errors()
                ]
                continue

            # 3) Business-rule validation.
            validation_errors = semantic_validation_errors(invoice)
            if not validation_errors:
                break  # clean extraction; stop retrying

        latency_ms = int((time.perf_counter() - start) * 1000)

        if invoice is None:
            invoice = Invoice()  # empty; everything will be flagged for review

        overall, field_confidences, needs_review = compute_confidence(
            invoice,
            last_payload.get("field_confidences") if isinstance(last_payload, dict) else None,
            validation_errors,
            settings.confidence_threshold,
        )

        cost_usd = settings.estimate_cost_usd(last_model, prompt_tokens, completion_tokens)

        return ExtractionOutcome(
            invoice=invoice,
            data=invoice.model_dump(mode="json"),
            raw_output=last_payload,
            confidence=overall,
            field_confidences=field_confidences,
            validation_errors=validation_errors,
            needs_review=needs_review,
            provider=self._provider.name,
            model=last_model,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
            attempt=total_attempts if invoice is None else min(total_attempts, attempt),
        )
