"""RAG retrieval over pgvector + relational lookups.

Given an invoice, gather the evidence the classifier reasons over:
  * similar past invoices (vector similarity on per-document summary chunks)
  * matching accounting/tax policy snippets
  * vendor-specific rules
  * approval history for the vendor
  * duplicate detection (exact invoice_number+vendor, or near-duplicate)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    import psycopg

_SUMMARY_FIELDS = ("vendor", "invoice_number", "amount", "currency", "invoice_date", "due_date")


def build_invoice_summary(invoice: dict[str, Any], parsed_text: str, max_chars: int = 800) -> str:
    """A compact, embeddable representation of an invoice (fields + text head)."""
    parts: list[str] = []
    for key in _SUMMARY_FIELDS:
        value = invoice.get(key)
        if value not in (None, ""):
            parts.append(f"{key}: {value}")
    for item in (invoice.get("line_items") or [])[:10]:
        desc = item.get("description") if isinstance(item, dict) else None
        if desc:
            parts.append(f"item: {desc}")
    summary = " | ".join(parts)
    return f"{summary}\n{parsed_text[:max_chars]}".strip()


def compute_duplicate_risk(
    duplicate: Optional[dict[str, Any]],
    similar: list[dict[str, Any]],
    invoice: dict[str, Any],
) -> str:
    """Shared duplicate-risk heuristic (used by both DB and in-memory retrievers)."""
    if duplicate:
        return "high"
    amount = invoice.get("amount")
    for s in similar:
        if s.get("score", 0) >= 0.97 and amount is not None and s.get("amount") == amount:
            return "medium"
    for s in similar:
        if s.get("score", 0) >= 0.90:
            return "low"
    return "none"


@dataclass
class RetrievalResult:
    similar_invoices: list[dict[str, Any]] = field(default_factory=list)
    policies: list[dict[str, Any]] = field(default_factory=list)
    vendor_rules: list[dict[str, Any]] = field(default_factory=list)
    approval_history: list[dict[str, Any]] = field(default_factory=list)
    duplicate_of: Optional[dict[str, Any]] = None
    duplicate_risk: str = "none"

    def to_evidence(self) -> dict[str, Any]:
        return {
            "similar_invoices": self.similar_invoices,
            "policies": self.policies,
            "vendor_rules": self.vendor_rules,
            "approval_history": self.approval_history,
            "duplicate_of": self.duplicate_of,
            "duplicate_risk": self.duplicate_risk,
        }


class Retriever:
    def __init__(self, conn: psycopg.Connection, top_k: int = 5):
        self._conn = conn
        self._top_k = top_k

    def _query(self, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def similar_invoices(self, document_id: str, vec_literal: str) -> list[dict[str, Any]]:
        rows = self._query(
            """
            SELECT dc.document_id::text AS document_id,
                   d.filename,
                   1 - (dc.embedding <=> %(vec)s::vector) AS score,
                   e.vendor, e.amount,
                   c.category
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            LEFT JOIN LATERAL (
                SELECT data->>'vendor' AS vendor, (data->>'amount')::float AS amount
                FROM extractions WHERE document_id = dc.document_id
                ORDER BY created_at DESC LIMIT 1
            ) e ON true
            LEFT JOIN LATERAL (
                SELECT category FROM classifications WHERE document_id = dc.document_id
                ORDER BY created_at DESC LIMIT 1
            ) c ON true
            WHERE dc.document_id <> %(doc)s
              AND (dc.metadata->>'kind') = 'summary'
            ORDER BY dc.embedding <=> %(vec)s::vector
            LIMIT %(k)s
            """,
            {"vec": vec_literal, "doc": document_id, "k": self._top_k},
        )
        for r in rows:
            r["score"] = round(float(r["score"]), 4)
        return rows

    def knowledge(
        self, kind: str, vec_literal: str, vendor: Optional[str], k: int
    ) -> list[dict[str, Any]]:
        rows = self._query(
            """
            SELECT id::text AS id, kind, title, vendor, content, metadata,
                   1 - (embedding <=> %(vec)s::vector) AS score
            FROM knowledge_base
            WHERE kind = %(kind)s
              AND (%(vendor)s IS NULL OR vendor IS NULL OR lower(vendor) = lower(%(vendor)s))
            ORDER BY embedding <=> %(vec)s::vector
            LIMIT %(k)s
            """,
            {"vec": vec_literal, "kind": kind, "vendor": vendor, "k": k},
        )
        for r in rows:
            r["score"] = round(float(r["score"]), 4)
        return rows

    def approval_history(self, document_id: str, vendor: Optional[str], k: int = 5) -> list[dict]:
        if not vendor:
            return []
        return self._query(
            """
            SELECT d.id::text AS document_id, d.review_status, e.vendor, c.category
            FROM documents d
            LEFT JOIN LATERAL (
                SELECT data->>'vendor' AS vendor FROM extractions
                WHERE document_id = d.id ORDER BY created_at DESC LIMIT 1
            ) e ON true
            LEFT JOIN LATERAL (
                SELECT category FROM classifications
                WHERE document_id = d.id ORDER BY created_at DESC LIMIT 1
            ) c ON true
            WHERE d.id <> %(doc)s
              AND d.review_status <> 'unreviewed'
              AND e.vendor IS NOT NULL
              AND lower(e.vendor) = lower(%(vendor)s)
            ORDER BY d.updated_at DESC
            LIMIT %(k)s
            """,
            {"doc": document_id, "vendor": vendor, "k": k},
        )

    def find_duplicate(
        self, document_id: str, invoice_number: Optional[str], vendor: Optional[str]
    ) -> Optional[dict[str, Any]]:
        if not invoice_number:
            return None
        rows = self._query(
            """
            SELECT d.id::text AS document_id,
                   e.data->>'invoice_number' AS invoice_number,
                   e.data->>'vendor' AS vendor
            FROM extractions e
            JOIN documents d ON d.id = e.document_id
            WHERE d.id <> %(doc)s
              AND e.data->>'invoice_number' IS NOT NULL
              AND lower(e.data->>'invoice_number') = lower(%(inv)s)
              AND lower(coalesce(e.data->>'vendor', '')) = lower(coalesce(%(vendor)s, ''))
            ORDER BY e.created_at DESC
            LIMIT 1
            """,
            {"doc": document_id, "inv": invoice_number, "vendor": vendor},
        )
        if not rows:
            return None
        row = rows[0]
        row["reason"] = "same vendor and invoice number as an existing document"
        return row

    def _duplicate_risk(
        self, duplicate: Optional[dict], similar: list[dict], invoice: dict[str, Any]
    ) -> str:
        return compute_duplicate_risk(duplicate, similar, invoice)

    def retrieve(
        self, *, document_id: str, invoice: dict[str, Any], vec_literal: str
    ) -> RetrievalResult:
        vendor = invoice.get("vendor")
        similar = self.similar_invoices(document_id, vec_literal)
        policies = self.knowledge("policy", vec_literal, vendor=None, k=self._top_k)
        vendor_rules = self.knowledge("vendor_rule", vec_literal, vendor=vendor, k=3)
        history = self.approval_history(document_id, vendor)
        duplicate = self.find_duplicate(document_id, invoice.get("invoice_number"), vendor)
        risk = self._duplicate_risk(duplicate, similar, invoice)
        return RetrievalResult(
            similar_invoices=similar,
            policies=policies,
            vendor_rules=vendor_rules,
            approval_history=history,
            duplicate_of=duplicate,
            duplicate_risk=risk,
        )
