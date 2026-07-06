"""Deterministic offline embeddings.

Uses stable signed feature hashing (hashlib, NOT Python's salted hash()) over
word tokens, then L2-normalises. This gives real *lexical* similarity — two
invoices from the same vendor with overlapping wording land near each other —
while being fully reproducible across process restarts (so stored vectors stay
comparable). It is a stand-in for a real embedding model, not a replacement.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Sequence

from .base import EmbeddingProvider

_TOKEN = re.compile(r"[a-z0-9]+")


def _bucket(token: str, dim: int) -> tuple[int, float]:
    digest = hashlib.md5(token.encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "little") % dim
    sign = 1.0 if digest[4] & 1 else -1.0
    return idx, sign


class MockEmbeddingProvider(EmbeddingProvider):
    name = "mock"

    def __init__(self, dim: int = 1536, model: str = "mock-embedding"):
        self.dim = dim
        self.model = model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_text(t) for t in texts]

    def _embed_text(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _TOKEN.findall(text.lower()):
            idx, sign = _bucket(token, self.dim)
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [v / norm for v in vec]
