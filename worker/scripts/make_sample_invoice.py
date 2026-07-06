"""Generate a sample invoice PDF for local demos.

Usage (from the worker/ directory, with deps installed):
    python scripts/make_sample_invoice.py [output.pdf]

Requires PyMuPDF (already a worker dependency).
"""

from __future__ import annotations

import sys

import fitz  # PyMuPDF

LINES = [
    "ACME Supplies Ltd",
    "123 Market Street, Berlin",
    "",
    "Invoice Number: INV-2026-0182",
    "Invoice Date: 2026-07-01",
    "Due Date: 2026-08-01",
    "",
    "Bill To: Contoso GmbH",
    "",
    "Description            Qty    Unit price    Total",
    "Widget A                 2       100.00     200.00",
    "Consulting services     10       104.05    1040.50",
    "",
    "Subtotal:  EUR 1240.50",
    "VAT (0%):  EUR 0.00",
    "Total Due: EUR 1,240.50",
]


def main() -> None:
    out = sys.argv[1] if len(sys.argv) > 1 else "sample_invoice.pdf"
    doc = fitz.open()
    page = doc.new_page()
    y = 72.0
    for line in LINES:
        page.insert_text((72, y), line, fontsize=11, fontname="helv")
        y += 18.0
    doc.save(out)
    doc.close()
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
