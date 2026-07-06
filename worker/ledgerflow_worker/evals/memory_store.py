"""In-memory RAG corpus for offline evaluation.

Mirrors the DB-backed `Retriever` but keeps everything in memory (brute-force
cosine over mock/OpenAI embeddings), so the eval harness needs no database and
stays fully reproducible.
"""

from __future__ import annotations

from typing import Any, Optional

from ..embeddings.base import EmbeddingProvider
from ..knowledge_seed import all_entries
from ..retrieval import RetrievalResult, build_invoice_summary, compute_duplicate_risk


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _norm(v: Any) -> str:
    return str(v or "").strip().lower()


class InMemoryCorpus:
    def __init__(self, embeddings: EmbeddingProvider, top_k: int = 5):
        self._embeddings = embeddings
        self._top_k = top_k
        self._invoices: list[dict[str, Any]] = []
        self._kb: list[dict[str, Any]] = []

    def load_knowledge(self) -> None:
        entries = all_entries()
        vectors = self._embeddings.embed([f"{e['title']}. {e['content']}" for e in entries])
        for entry, vec in zip(entries, vectors):
            self._kb.append({**entry, "vector": vec})

    def add_invoice(
        self,
        case_id: str,
        invoice: dict[str, Any],
        text: str,
        *,
        review_status: str = "approved",
        category: Optional[str] = None,
    ) -> None:
        vec = self._embeddings.embed_one(build_invoice_summary(invoice, text))
        self._invoices.append(
            {
                "id": case_id,
                "invoice": invoice,
                "vector": vec,
                "review_status": review_status,
                "category": category,
            }
        )

    def _search_kb(
        self, qvec: list[float], kind: str, vendor: Optional[str], k: int
    ) -> list[dict[str, Any]]:
        scored: list[dict[str, Any]] = []
        for entry in self._kb:
            if entry["kind"] != kind:
                continue
            if kind == "vendor_rule" and vendor and entry.get("vendor") and _norm(
                entry["vendor"]
            ) != _norm(vendor):
                continue
            scored.append(
                {
                    "id": entry["title"],
                    "kind": entry["kind"],
                    "title": entry["title"],
                    "vendor": entry.get("vendor"),
                    "content": entry["content"],
                    "metadata": entry.get("metadata"),
                    "score": round(_cos(qvec, entry["vector"]), 4),
                }
            )
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

    def retrieve(self, case_id: str, invoice: dict[str, Any], text: str) -> RetrievalResult:
        qvec = self._embeddings.embed_one(build_invoice_summary(invoice, text))
        vendor = invoice.get("vendor")

        scored_invoices: list[dict[str, Any]] = []
        for inv in self._invoices:
            if inv["id"] == case_id:
                continue
            scored_invoices.append(
                {
                    "document_id": inv["id"],
                    "filename": None,
                    "vendor": inv["invoice"].get("vendor"),
                    "amount": inv["invoice"].get("amount"),
                    "category": inv.get("category"),
                    "score": round(_cos(qvec, inv["vector"]), 4),
                }
            )
        scored_invoices.sort(key=lambda x: x["score"], reverse=True)
        similar = scored_invoices[: self._top_k]

        policies = self._search_kb(qvec, "policy", None, self._top_k)
        vendor_rules = self._search_kb(qvec, "vendor_rule", vendor, 3)

        approval_history = [
            {
                "document_id": inv["id"],
                "review_status": inv["review_status"],
                "vendor": inv["invoice"].get("vendor"),
                "category": inv.get("category"),
            }
            for inv in self._invoices
            if inv["id"] != case_id
            and vendor
            and _norm(inv["invoice"].get("vendor")) == _norm(vendor)
            and inv["review_status"] != "unreviewed"
        ][:5]

        duplicate = None
        invoice_number = invoice.get("invoice_number")
        if invoice_number:
            for inv in self._invoices:
                if inv["id"] == case_id:
                    continue
                if _norm(inv["invoice"].get("invoice_number")) == _norm(invoice_number) and _norm(
                    inv["invoice"].get("vendor")
                ) == _norm(vendor):
                    duplicate = {
                        "document_id": inv["id"],
                        "invoice_number": invoice_number,
                        "vendor": vendor,
                        "reason": "same vendor and invoice number as an existing document",
                    }
                    break

        risk = compute_duplicate_risk(duplicate, similar, invoice)
        return RetrievalResult(
            similar_invoices=similar,
            policies=policies,
            vendor_rules=vendor_rules,
            approval_history=approval_history,
            duplicate_of=duplicate,
            duplicate_risk=risk,
        )
