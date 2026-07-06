"""Embedding provider abstraction (mirrors the LLM provider pattern)."""

from __future__ import annotations

import abc
from typing import Sequence


class EmbeddingProvider(abc.ABC):
    name: str
    model: str
    dim: int

    @abc.abstractmethod
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


def to_vector_literal(vec: Sequence[float]) -> str:
    """Render a vector as a pgvector text literal: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"
