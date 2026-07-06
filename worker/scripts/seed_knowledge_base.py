"""Seed the RAG knowledge base with accounting policies and vendor rules.

Usage (from the worker/ directory, DB up and deps installed):
    python scripts/seed_knowledge_base.py

Uses the configured embedding provider (mock by default, so no API key needed).
Re-running resets the knowledge_base table.
"""

from __future__ import annotations

import os
import sys

# Allow running as `python scripts/seed_knowledge_base.py` from worker/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from psycopg.types.json import Jsonb  # noqa: E402

from ledgerflow_worker.config import get_settings  # noqa: E402
from ledgerflow_worker.db import connect  # noqa: E402
from ledgerflow_worker.embeddings import build_embedding_provider, to_vector_literal  # noqa: E402
from ledgerflow_worker.knowledge_seed import POLICIES, VENDOR_RULES  # noqa: E402


def seed() -> None:
    settings = get_settings()
    embeddings = build_embedding_provider(settings)

    rows: list[tuple[str, str, str | None, str, dict]] = []
    for p in POLICIES:
        rows.append(("policy", p["title"], None, p["content"], p["metadata"]))
    for r in VENDOR_RULES:
        rows.append(("vendor_rule", r["title"], r["vendor"], r["content"], r["metadata"]))

    texts = [f"{title}. {content}" for (_, title, _, content, _) in rows]
    vectors = embeddings.embed(texts)

    conn = connect(settings.database_url)
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM knowledge_base")
            for (kind, title, vendor, content, meta), vec in zip(rows, vectors):
                cur.execute(
                    """
                    INSERT INTO knowledge_base (kind, title, vendor, content, embedding, metadata)
                    VALUES (%s, %s, %s, %s, %s::vector, %s)
                    """,
                    (kind, title, vendor, content, to_vector_literal(vec), Jsonb(meta)),
                )
        conn.commit()
        print(f"seeded {len(rows)} knowledge base entries "
              f"(provider={embeddings.name}, model={embeddings.model})")
    finally:
        conn.close()


if __name__ == "__main__":
    seed()
