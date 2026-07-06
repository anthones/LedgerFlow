"""Deterministic mock LLM provider.

Runs the entire pipeline with NO API key. It applies simple regex heuristics
to the document text so results are plausible on real invoices and 100%
reproducible — which also makes it a stable baseline for the eval harness.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from .base import LLMProvider, LLMResponse

_CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY"}
_CURRENCY_CODES = ("EUR", "USD", "GBP", "JPY", "CHF", "SEK", "NOK", "DKK", "PLN", "CAD", "AUD")

_AMOUNT_RE = re.compile(r"(?<!\d)(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})|\d+[.,]\d{2})")
_INVOICE_NO_RE = re.compile(
    r"invoice\s*(?:no\.?|number|num\.?|#)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-\/]{2,})",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4})"
)
_TOTAL_LINE_RE = re.compile(r"(total|amount due|balance due|grand total)", re.IGNORECASE)


def _normalize_number(raw: str) -> Optional[float]:
    s = raw.strip()
    # Heuristic: if both separators present, the last one is the decimal sep.
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        # treat comma as decimal if it looks like cents
        if re.search(r",\d{2}$", s):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _find_amount(text: str) -> tuple[Optional[float], float]:
    # Prefer numbers on lines mentioning a total.
    best: Optional[float] = None
    conf = 0.0
    for line in text.splitlines():
        if _TOTAL_LINE_RE.search(line):
            matches = _AMOUNT_RE.findall(line)
            for m in matches:
                val = _normalize_number(m)
                if val is not None and (best is None or val > best):
                    best = val
                    conf = 0.8
    if best is None:
        # Fall back to the largest monetary-looking number in the doc.
        candidates = [
            v for v in (_normalize_number(m) for m in _AMOUNT_RE.findall(text)) if v is not None
        ]
        if candidates:
            best = max(candidates)
            conf = 0.5
    return best, conf


def _find_currency(text: str) -> tuple[Optional[str], float]:
    for code in _CURRENCY_CODES:
        if re.search(rf"\b{code}\b", text):
            return code, 0.8
    for symbol, code in _CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code, 0.7
    return None, 0.0


def _find_invoice_number(text: str) -> tuple[Optional[str], float]:
    m = _INVOICE_NO_RE.search(text)
    if m:
        return m.group(1).strip().rstrip(".,"), 0.75
    return None, 0.0


def _find_dates(text: str) -> tuple[Optional[str], Optional[str], float, float]:
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    inv_conf = 0.0
    due_conf = 0.0
    for line in text.splitlines():
        m = _DATE_RE.search(line)
        if not m:
            continue
        token = m.group(1)
        if re.search(r"due", line, re.IGNORECASE) and due_date is None:
            due_date = token
            due_conf = 0.7
        elif invoice_date is None:
            invoice_date = token
            inv_conf = 0.6
    return invoice_date, due_date, inv_conf, due_conf


def _find_vendor(text: str) -> tuple[Optional[str], float]:
    for line in text.splitlines():
        stripped = line.strip()
        if len(stripped) >= 2 and not _DATE_RE.search(stripped):
            return stripped[:120], 0.5
    return None, 0.0


class MockProvider(LLMProvider):
    name = "mock"

    def complete_json(self, *, system: str, user: str, model: str) -> LLMResponse:
        # `user` contains the document text wrapped by build_user_prompt (or a
        # repair prompt). Recover just the document text for the heuristics.
        from ..extraction.prompts import strip_to_document_text  # lazy: avoid import cycle

        text = strip_to_document_text(user)
        amount, amount_c = _find_amount(text)
        currency, currency_c = _find_currency(text)
        invoice_number, inv_no_c = _find_invoice_number(text)
        invoice_date, due_date, inv_date_c, due_c = _find_dates(text)
        vendor, vendor_c = _find_vendor(text)

        payload = {
            "vendor": vendor,
            "invoice_number": invoice_number,
            "amount": amount,
            "currency": currency,
            "invoice_date": invoice_date,
            "due_date": due_date,
            "line_items": [],
            "field_confidences": {
                "vendor": round(vendor_c, 2),
                "invoice_number": round(inv_no_c, 2),
                "amount": round(amount_c, 2),
                "currency": round(currency_c, 2),
                "invoice_date": round(inv_date_c, 2),
                "due_date": round(due_c, 2),
            },
        }
        out = json.dumps(payload)
        return LLMResponse(
            text=out,
            model="mock",
            prompt_tokens=len(user) // 4,
            completion_tokens=len(out) // 4,
            raw={"provider": "mock"},
        )
