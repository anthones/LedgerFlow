"""Thin Postgres access layer for the worker.

The `jobs` table is the contract with the Next.js app: the app inserts a
`queued` job, the worker claims it atomically with `FOR UPDATE SKIP LOCKED`
so multiple workers can run safely.
"""

from __future__ import annotations

from typing import Any, Optional

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def connect(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, row_factory=dict_row, autocommit=False)


def claim_next_job(conn: psycopg.Connection, worker_id: str) -> Optional[dict[str, Any]]:
    """Atomically claim the oldest queued job. Returns the job row or None."""
    sql = """
        UPDATE jobs
        SET status = 'running',
            attempts = attempts + 1,
            started_at = now(),
            locked_by = %s,
            locked_at = now()
        WHERE id = (
            SELECT id FROM jobs
            WHERE status = 'queued' AND attempts < max_attempts
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        RETURNING *;
    """
    with conn.cursor() as cur:
        cur.execute(sql, (worker_id,))
        row = cur.fetchone()
    conn.commit()
    return row


def get_document(conn: psycopg.Connection, document_id: str) -> Optional[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM documents WHERE id = %s", (document_id,))
        return cur.fetchone()


def update_document_status(
    conn: psycopg.Connection,
    document_id: str,
    status: str,
    error: Optional[str] = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE documents SET status = %s, error = %s, updated_at = now() WHERE id = %s",
            (status, error, document_id),
        )
    conn.commit()


def insert_parse(
    conn: psycopg.Connection,
    *,
    document_id: str,
    parser: str,
    page_count: int,
    char_count: int,
    ir: dict[str, Any],
) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO document_parses (document_id, parser, page_count, char_count, ir)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (document_id, parser, page_count, char_count, Jsonb(ir)),
        )
        parse_id = cur.fetchone()["id"]
    conn.commit()
    return str(parse_id)


def insert_extraction(conn: psycopg.Connection, record: dict[str, Any]) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO extractions (
                document_id, job_id, schema_version, provider, model,
                raw_output, data, confidence, field_confidences,
                validation_errors, needs_review, latency_ms,
                prompt_tokens, completion_tokens, cost_usd, attempt
            ) VALUES (
                %(document_id)s, %(job_id)s, %(schema_version)s, %(provider)s, %(model)s,
                %(raw_output)s, %(data)s, %(confidence)s, %(field_confidences)s,
                %(validation_errors)s, %(needs_review)s, %(latency_ms)s,
                %(prompt_tokens)s, %(completion_tokens)s, %(cost_usd)s, %(attempt)s
            )
            RETURNING id
            """,
            {
                **record,
                "raw_output": Jsonb(record.get("raw_output")),
                "data": Jsonb(record.get("data")),
                "field_confidences": Jsonb(record.get("field_confidences")),
                "validation_errors": Jsonb(record.get("validation_errors")),
            },
        )
        extraction_id = cur.fetchone()["id"]
    conn.commit()
    return str(extraction_id)


def succeed_job(conn: psycopg.Connection, job_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE jobs SET status = 'succeeded', error = NULL, finished_at = now() WHERE id = %s",
            (job_id,),
        )
    conn.commit()


def fail_or_requeue_job(conn: psycopg.Connection, job: dict[str, Any], error: str) -> bool:
    """Mark a job failed, or re-queue it if attempts remain.

    Returns True if the failure is terminal (job.status == 'failed').
    """
    terminal = job["attempts"] >= job["max_attempts"]
    new_status = "failed" if terminal else "queued"
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE jobs
            SET status = %s,
                error = %s,
                locked_by = NULL,
                locked_at = NULL,
                finished_at = CASE WHEN %s = 'failed' THEN now() ELSE NULL END
            WHERE id = %s
            """,
            (new_status, error, new_status, job["id"]),
        )
    conn.commit()
    return terminal


# --- MVP 2: RAG chunks + classification -----------------------------------

def delete_document_chunks(conn: psycopg.Connection, document_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM document_chunks WHERE document_id = %s", (document_id,))
    conn.commit()


def insert_document_chunk(
    conn: psycopg.Connection,
    *,
    document_id: str,
    chunk_index: int,
    content: str,
    embedding_literal: str,
    metadata: dict[str, Any],
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO document_chunks (document_id, chunk_index, content, embedding, metadata)
            VALUES (%s, %s, %s, %s::vector, %s)
            """,
            (document_id, chunk_index, content, embedding_literal, Jsonb(metadata)),
        )
    conn.commit()


def insert_classification(conn: psycopg.Connection, record: dict[str, Any]) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO classifications (
                document_id, extraction_id, category, cost_type, recurring,
                recommended_approver, duplicate_risk, duplicate_of, confidence,
                needs_review, reasoning, evidence, provider, model,
                prompt_tokens, completion_tokens, cost_usd, latency_ms
            ) VALUES (
                %(document_id)s, %(extraction_id)s, %(category)s, %(cost_type)s, %(recurring)s,
                %(recommended_approver)s, %(duplicate_risk)s, %(duplicate_of)s, %(confidence)s,
                %(needs_review)s, %(reasoning)s, %(evidence)s, %(provider)s, %(model)s,
                %(prompt_tokens)s, %(completion_tokens)s, %(cost_usd)s, %(latency_ms)s
            )
            RETURNING id
            """,
            {**record, "evidence": Jsonb(record.get("evidence"))},
        )
        classification_id = cur.fetchone()["id"]
    conn.commit()
    return str(classification_id)


# --- MVP 3: evaluation runs -----------------------------------------------

def insert_eval_run(conn: psycopg.Connection, record: dict[str, Any]) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO eval_runs (
                label, provider, model, extraction_prompt_version,
                classification_prompt_version, dataset_size, metrics
            ) VALUES (
                %(label)s, %(provider)s, %(model)s, %(extraction_prompt_version)s,
                %(classification_prompt_version)s, %(dataset_size)s, %(metrics)s
            )
            RETURNING id
            """,
            {**record, "metrics": Jsonb(record.get("metrics"))},
        )
        run_id = cur.fetchone()["id"]
    conn.commit()
    return str(run_id)


def insert_eval_result(conn: psycopg.Connection, record: dict[str, Any]) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO eval_results (
                run_id, case_id, field_accuracy, category_correct, cost_type_correct,
                hallucinated_count, predicted_needs_review, should_review, retrieval_hit,
                latency_ms, cost_usd, details
            ) VALUES (
                %(run_id)s, %(case_id)s, %(field_accuracy)s, %(category_correct)s,
                %(cost_type_correct)s, %(hallucinated_count)s, %(predicted_needs_review)s,
                %(should_review)s, %(retrieval_hit)s, %(latency_ms)s, %(cost_usd)s, %(details)s
            )
            """,
            {**record, "details": Jsonb(record.get("details"))},
        )
    conn.commit()
