"""Seed content for the RAG knowledge base.

Shared by the seed script (worker/scripts/seed_knowledge_base.py) and the eval
harness (which builds an in-memory corpus from the same policies/rules).
"""

from __future__ import annotations

POLICIES: list[dict] = [
    {
        "title": "Software subscriptions",
        "content": "SaaS and software subscription fees (monthly or annual) are operating "
        "expenses (OPEX) and are typically recurring.",
        "metadata": {"category": "Software Subscription", "cost_type": "OPEX", "recurring": True},
    },
    {
        "title": "Cloud infrastructure",
        "content": "Cloud hosting, compute and storage usage fees are OPEX and usually "
        "recurring on a monthly basis.",
        "metadata": {"category": "Cloud Infrastructure", "cost_type": "OPEX", "recurring": True},
    },
    {
        "title": "Office supplies",
        "content": "Consumable office supplies and stationery are OPEX and generally "
        "non-recurring.",
        "metadata": {"category": "Office Supplies", "cost_type": "OPEX", "recurring": False},
    },
    {
        "title": "IT hardware capitalisation",
        "content": "Hardware and equipment purchases above EUR 1,000 are capitalised as "
        "fixed assets (CAPEX); below that threshold they are expensed as OPEX.",
        "metadata": {"category": "IT Hardware", "cost_type": "CAPEX", "recurring": False},
    },
    {
        "title": "Professional services",
        "content": "Consulting, legal, audit and accounting fees are OPEX.",
        "metadata": {"category": "Professional Services", "cost_type": "OPEX", "recurring": False},
    },
    {
        "title": "Travel and entertainment",
        "content": "Travel, accommodation and client entertainment expenses are OPEX.",
        "metadata": {"category": "Travel & Entertainment", "cost_type": "OPEX", "recurring": False},
    },
    {
        "title": "Cost of goods sold",
        "content": "Direct materials and inventory purchased for resale are recorded as COGS.",
        "metadata": {"category": "Inventory / COGS", "cost_type": "COGS", "recurring": False},
    },
    {
        "title": "Approval thresholds",
        "content": "Invoices under EUR 1,000 are approved by a Team Lead; under EUR 10,000 by "
        "the Finance Manager; EUR 10,000 and above require CFO approval.",
        "metadata": {},
    },
    {
        "title": "Duplicate invoices",
        "content": "An invoice sharing the same vendor and invoice number as an existing record "
        "is a duplicate and must not be paid twice.",
        "metadata": {},
    },
]

VENDOR_RULES: list[dict] = [
    {
        "title": "ACME Supplies Ltd — office supplies",
        "vendor": "ACME Supplies Ltd",
        "content": "ACME Supplies Ltd invoices are office supplies, booked as OPEX and "
        "non-recurring.",
        "metadata": {"category": "Office Supplies", "cost_type": "OPEX", "recurring": False},
    },
    {
        "title": "Amazon Web Services — cloud infrastructure",
        "vendor": "Amazon Web Services",
        "content": "Amazon Web Services invoices are cloud infrastructure, booked as OPEX and "
        "recurring monthly.",
        "metadata": {"category": "Cloud Infrastructure", "cost_type": "OPEX", "recurring": True},
    },
    {
        "title": "GitHub — software subscription",
        "vendor": "GitHub",
        "content": "GitHub invoices are a software subscription, booked as OPEX and recurring.",
        "metadata": {"category": "Software Subscription", "cost_type": "OPEX", "recurring": True},
    },
    {
        "title": "Contoso Consulting — professional services",
        "vendor": "Contoso Consulting",
        "content": "Contoso Consulting invoices are professional services, booked as OPEX.",
        "metadata": {"category": "Professional Services", "cost_type": "OPEX", "recurring": False},
    },
]


def all_entries() -> list[dict]:
    """Return every KB entry with a normalised shape: kind/title/vendor/content/metadata."""
    entries: list[dict] = []
    for p in POLICIES:
        entries.append(
            {"kind": "policy", "title": p["title"], "vendor": None,
             "content": p["content"], "metadata": p["metadata"]}
        )
    for r in VENDOR_RULES:
        entries.append(
            {"kind": "vendor_rule", "title": r["title"], "vendor": r["vendor"],
             "content": r["content"], "metadata": r["metadata"]}
        )
    return entries
