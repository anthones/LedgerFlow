"""OpenAI embeddings (lazy import)."""

from __future__ import annotations

from typing import Sequence

from .base import EmbeddingProvider


class OpenAIEmbeddingProvider(EmbeddingProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str, dim: int):
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required for the openai embedding provider.")
        from openai import OpenAI  # lazy import

        self._client = OpenAI(api_key=api_key)
        self.model = model
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        resp = self._client.embeddings.create(
            model=self.model, input=list(texts), dimensions=self.dim
        )
        return [item.embedding for item in resp.data]
