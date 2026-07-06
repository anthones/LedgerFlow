"""Embedding provider factory."""

from __future__ import annotations

from ..config import Settings
from .base import EmbeddingProvider, to_vector_literal
from .mock import MockEmbeddingProvider
from .openai_embed import OpenAIEmbeddingProvider


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    provider = (settings.embedding_provider or "mock").lower()
    if provider == "mock":
        return MockEmbeddingProvider(dim=settings.embedding_dim)
    if provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
            dim=settings.embedding_dim,
        )
    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {settings.embedding_provider!r}")


__all__ = [
    "EmbeddingProvider",
    "MockEmbeddingProvider",
    "OpenAIEmbeddingProvider",
    "build_embedding_provider",
    "to_vector_literal",
]
