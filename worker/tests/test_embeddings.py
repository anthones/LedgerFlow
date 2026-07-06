from ledgerflow_worker.embeddings.base import to_vector_literal
from ledgerflow_worker.embeddings.mock import MockEmbeddingProvider


def _cos(a: list[float], b: list[float]) -> float:
    # vectors are L2-normalised, so the dot product is the cosine similarity.
    return sum(x * y for x, y in zip(a, b))


def test_dimension_and_determinism():
    e = MockEmbeddingProvider(dim=64)
    v1 = e.embed_one("ACME Supplies invoice office paper")
    v2 = e.embed_one("ACME Supplies invoice office paper")
    assert len(v1) == 64
    assert v1 == v2  # stable across calls (hashlib, not salted hash())


def test_similarity_reflects_lexical_overlap():
    e = MockEmbeddingProvider(dim=512)
    base = e.embed_one("cloud infrastructure aws compute hosting monthly")
    close = e.embed_one("aws cloud hosting compute monthly usage")
    far = e.embed_one("office paper stapler pens stationery")
    assert _cos(base, close) > _cos(base, far)


def test_identical_text_is_maximally_similar():
    e = MockEmbeddingProvider(dim=256)
    v = e.embed_one("github software subscription monthly")
    assert abs(_cos(v, v) - 1.0) < 1e-6


def test_vector_literal_format():
    lit = to_vector_literal([0.1, 0.2, 0.3])
    assert lit.startswith("[") and lit.endswith("]")
    assert lit.count(",") == 2
