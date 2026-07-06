"""Prompt construction for structured invoice extraction."""

from __future__ import annotations

PROMPT_VERSION = "extract.v1"

DOC_START = "----- DOCUMENT TEXT START -----"
DOC_END = "----- DOCUMENT TEXT END -----"

SYSTEM_PROMPT = """\
You are LedgerFlow, a precise invoice data extraction engine for an accounting team.
You convert raw document text into a single strict JSON object.

Rules:
- Return ONLY a JSON object. No prose, no markdown, no code fences.
- If a value is not present in the text, use null. NEVER guess or invent values.
- amount is the invoice grand total as a number (no currency symbol, no thousands separators).
- currency is a 3-letter ISO 4217 code (e.g. EUR, USD, GBP) when determinable, else null.
- Dates use ISO format YYYY-MM-DD.
- line_items is an array; use [] if none are clearly itemised.
- field_confidences maps each field name to your confidence in [0,1].

Output JSON shape:
{
  "vendor": string|null,
  "invoice_number": string|null,
  "amount": number|null,
  "currency": string|null,
  "invoice_date": "YYYY-MM-DD"|null,
  "due_date": "YYYY-MM-DD"|null,
  "line_items": [
    {"description": string, "quantity": number|null, "unit_price": number|null, "total": number|null}
  ],
  "field_confidences": {
    "vendor": number, "invoice_number": number, "amount": number,
    "currency": number, "invoice_date": number, "due_date": number
  }
}
"""


def build_user_prompt(document_text: str, max_chars: int) -> str:
    text = document_text[:max_chars]
    return (
        "Extract the invoice fields from the following document text.\n\n"
        f"{DOC_START}\n"
        f"{text}\n"
        f"{DOC_END}"
    )


def strip_to_document_text(user: str) -> str:
    """Recover just the document text from a wrapped user prompt.

    Used by heuristic providers (e.g. the mock) that must ignore the
    instruction scaffolding. Falls back to the full string if markers absent.
    """
    if DOC_START in user and DOC_END in user:
        return user.split(DOC_START, 1)[1].split(DOC_END, 1)[0].strip()
    return user


def build_repair_prompt(previous_output: str, error: str) -> str:
    return (
        "Your previous response could not be validated.\n"
        f"Error: {error}\n\n"
        "Previous response:\n"
        f"{previous_output}\n\n"
        "Return a corrected JSON object that strictly matches the required shape. "
        "Return ONLY the JSON object."
    )
