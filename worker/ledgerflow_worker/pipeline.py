"""Job orchestration: parse -> extract -> (embed + retrieve + classify) -> persist."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

import psycopg

from . import db
from .classification import classification_needs_review, recommend_approver
from .config import Settings
from .embeddings.base import EmbeddingProvider, to_vector_literal
from .extraction import Extractor, ExtractionOutcome
from .llm.base import LLMProvider
from .observability import token_usage
from .parsing import get_parser
from .retrieval import Retriever, build_invoice_summary
from .storage import Storage

logger = logging.getLogger("ledgerflow.pipeline")


@dataclass
class WorkerContext:
    settings: Settings
    storage: Storage
    provider: LLMProvider
    extractor: Extractor
    embeddings: EmbeddingProvider
    classifier: Any  # MockClassifier | LLMClassifier (structural)
    tracer: Any  # NoopTracer | LangfuseTracer (structural)


def _has_signal(data: dict[str, Any]) -> bool:
    return any(data.get(k) for k in ("vendor", "invoice_number", "amount"))


def process_job(conn: psycopg.Connection, ctx: WorkerContext, job: dict[str, Any]) -> None:
    document_id = job["document_id"]
    doc = db.get_document(conn, document_id)
    if doc is None:
        raise ValueError(f"document {document_id} not found")

    db.update_document_status(conn, document_id, "processing")
    trace = ctx.tracer.trace(
        name="process_document",
        metadata={
            "document_id": document_id,
            "filename": doc["filename"],
            "job_id": str(job["id"]),
        },
    )
    try:
        # 1) Fetch + parse into the stable IR.
        with trace.span("parse", metadata={"content_type": doc["content_type"]}):
            raw_bytes = ctx.storage.download_bytes(doc["storage_key"])
            parser = get_parser(doc["content_type"], doc["filename"])
            parsed = parser.parse(
                raw_bytes, content_type=doc["content_type"], filename=doc["filename"]
            )
            db.insert_parse(
                conn,
                document_id=document_id,
                parser=parsed.parser,
                page_count=parsed.page_count,
                char_count=parsed.char_count,
                ir=parsed.to_ir(),
            )
        logger.info(
            "parsed document=%s parser=%s pages=%d chars=%d",
            document_id, parsed.parser, parsed.page_count, parsed.char_count,
        )

        # 2) Structured extraction with validation + confidence.
        outcome = ctx.extractor.extract(parsed.text)
        extraction_id = db.insert_extraction(
            conn,
            {
                "document_id": document_id,
                "job_id": job["id"],
                "schema_version": outcome.schema_version,
                "provider": outcome.provider,
                "model": outcome.model,
                "raw_output": outcome.raw_output,
                "data": outcome.data,
                "confidence": outcome.confidence,
                "field_confidences": outcome.field_confidences,
                "validation_errors": outcome.validation_errors,
                "needs_review": outcome.needs_review,
                "latency_ms": outcome.latency_ms,
                "prompt_tokens": outcome.prompt_tokens,
                "completion_tokens": outcome.completion_tokens,
                "cost_usd": outcome.cost_usd,
                "attempt": outcome.attempt,
            },
        )
        trace.generation(
            name="extraction",
            model=outcome.model,
            input=parsed.text[: ctx.settings.max_input_chars],
            output=outcome.data,
            usage=token_usage(outcome.prompt_tokens, outcome.completion_tokens),
            metadata={
                "provider": outcome.provider,
                "confidence": outcome.confidence,
                "needs_review": outcome.needs_review,
                "validation_errors": outcome.validation_errors,
                "attempt": outcome.attempt,
                "cost_usd": outcome.cost_usd,
            },
        )
        trace.score("extraction_confidence", outcome.confidence)
        logger.info(
            "extracted document=%s confidence=%.3f needs_review=%s model=%s",
            document_id, outcome.confidence, outcome.needs_review, outcome.model,
        )

        # 3) RAG classification (MVP 2).
        classification_review = False
        if ctx.settings.enable_classification and _has_signal(outcome.data):
            classification_review = _run_classification(
                conn, ctx, document_id, extraction_id, outcome, parsed.text, trace
            )

        # 4) Advance the document lifecycle (review if EITHER stage is unsure).
        needs_review = outcome.needs_review or classification_review
        new_status = "needs_review" if needs_review else "extracted"
        db.update_document_status(conn, document_id, new_status)
        trace.update(metadata={"final_status": new_status, "needs_review": needs_review})
        trace.score("needs_review", 1.0 if needs_review else 0.0)
        logger.info("document=%s final_status=%s", document_id, new_status)
    finally:
        ctx.tracer.flush()


def _run_classification(
    conn: psycopg.Connection,
    ctx: WorkerContext,
    document_id: str,
    extraction_id: Optional[str],
    outcome: ExtractionOutcome,
    parsed_text: str,
    trace: Any,
) -> bool:
    invoice = outcome.data
    settings = ctx.settings

    # Embed a compact invoice summary and (re)store it as the document's
    # retrieval chunk so future documents can find it.
    with trace.span("retrieve", metadata={"vendor": invoice.get("vendor")}):
        summary = build_invoice_summary(invoice, parsed_text)
        vec_literal = to_vector_literal(ctx.embeddings.embed_one(summary))
        db.delete_document_chunks(conn, document_id)
        db.insert_document_chunk(
            conn,
            document_id=document_id,
            chunk_index=0,
            content=summary,
            embedding_literal=vec_literal,
            metadata={"kind": "summary"},
        )
        retriever = Retriever(conn, top_k=settings.retrieval_top_k)
        retrieval = retriever.retrieve(
            document_id=document_id, invoice=invoice, vec_literal=vec_literal
        )

    suggestion, usage = ctx.classifier.classify(invoice, retrieval)
    approver = recommend_approver(invoice.get("amount"))
    needs_review = classification_needs_review(
        suggestion.confidence,
        retrieval.duplicate_risk,
        settings.classification_confidence_threshold,
        suggestion.category,
    )
    cost = settings.estimate_cost_usd(usage.model, usage.prompt_tokens, usage.completion_tokens)

    db.insert_classification(
        conn,
        {
            "document_id": document_id,
            "extraction_id": extraction_id,
            "category": suggestion.category,
            "cost_type": suggestion.cost_type,
            "recurring": suggestion.recurring,
            "recommended_approver": approver,
            "duplicate_risk": retrieval.duplicate_risk,
            "duplicate_of": retrieval.duplicate_of["document_id"] if retrieval.duplicate_of else None,
            "confidence": suggestion.confidence,
            "needs_review": needs_review,
            "reasoning": suggestion.reasoning,
            "evidence": retrieval.to_evidence(),
            "provider": usage.provider,
            "model": usage.model,
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "cost_usd": cost,
            "latency_ms": usage.latency_ms,
        },
    )
    trace.generation(
        name="classification",
        model=usage.model,
        input={
            "invoice": {k: invoice.get(k) for k in ("vendor", "amount", "currency")},
            "duplicate_risk": retrieval.duplicate_risk,
        },
        output={
            "category": suggestion.category,
            "cost_type": suggestion.cost_type,
            "recurring": suggestion.recurring,
            "approver": approver,
        },
        usage=token_usage(usage.prompt_tokens, usage.completion_tokens),
        metadata={
            "provider": usage.provider,
            "confidence": suggestion.confidence,
            "duplicate_risk": retrieval.duplicate_risk,
            "cost_usd": cost,
        },
    )
    trace.score("classification_confidence", suggestion.confidence)
    logger.info(
        "classified document=%s category=%s cost_type=%s dup_risk=%s conf=%.3f approver=%s",
        document_id, suggestion.category, suggestion.cost_type,
        retrieval.duplicate_risk, suggestion.confidence, approver,
    )
    return needs_review
