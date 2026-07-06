"""LLM provider factory."""

from __future__ import annotations

from ..config import Settings
from .base import LLMProvider, LLMResponse
from .mock_provider import MockProvider
from .openai_provider import OpenAIProvider


def build_provider(settings: Settings) -> LLMProvider:
    provider = (settings.llm_provider or "mock").lower()
    if provider == "mock":
        return MockProvider()
    if provider == "openai":
        return OpenAIProvider(api_key=settings.openai_api_key)
    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}")


__all__ = ["LLMProvider", "LLMResponse", "MockProvider", "OpenAIProvider", "build_provider"]
