"""Prompt construction for invoice classification (RAG-augmented)."""

from __future__ import annotations

from typing import Any

PROMPT_VERSION = "classify.v1"

SYSTEM_PROMPT = """\
You are LedgerFlow's accounting classifier. Given an invoice and retrieved
evidence (accounting policies, vendor rules, and similar past invoices), you
propose how to book the invoice.

Return ONLY a JSON object:
{
  "category": string|null,        // short label, e.g. "Software Subscription"
  "cost_type": "OPEX"|"CAPEX"|"COGS"|"Other"|null,
  "recurring": boolean|null,      // true if this is a recurring charge
  "confidence": number,           // your confidence in [0,1]
  "reasoning": string             // 1-2 sentences citing the evidence used
}

Rules:
- Prefer the vendor rule when one matches. Otherwise use policies and the
  categories of similar past invoices.
- Do NOT invent an approver or payment decision; that is handled separately.
- If evidence is weak, lower your confidence rather than guessing.
"""


def _fmt_kb(items: list[dict[str, Any]]) -> str:
    if not items:
        return "  (none)"
    return "\n".join(f"  - {i.get('title')}: {i.get('content')}" for i in items)


def _fmt_similar(items: list[dict[str, Any]]) -> str:
    if not items:
        return "  (none)"
    lines = []
    for i in items:
        cat = i.get("category") or "uncategorised"
        lines.append(
            f"  - vendor={i.get('vendor')} category={cat} similarity={i.get('score')}"
        )
    return "\n".join(lines)


def build_user_prompt(invoice: dict[str, Any], evidence: dict[str, Any]) -> str:
    fields = {k: invoice.get(k) for k in ("vendor", "invoice_number", "amount", "currency")}
    return (
        "INVOICE:\n"
        f"  vendor: {fields['vendor']}\n"
        f"  amount: {fields['amount']} {fields['currency']}\n"
        f"  invoice_number: {fields['invoice_number']}\n\n"
        "VENDOR RULES:\n"
        f"{_fmt_kb(evidence.get('vendor_rules', []))}\n\n"
        "POLICIES:\n"
        f"{_fmt_kb(evidence.get('policies', []))}\n\n"
        "SIMILAR PAST INVOICES:\n"
        f"{_fmt_similar(evidence.get('similar_invoices', []))}\n\n"
        "Classify the invoice."
    )
