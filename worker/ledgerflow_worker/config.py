"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

try:  # python-dotenv is a convenience; the worker still runs without it.
    from dotenv import load_dotenv

    load_dotenv()
except ModuleNotFoundError:
    pass


def _get(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _get_float(name: str, default: float) -> float:
    try:
        return float(_get(name) or default)
    except (TypeError, ValueError):
        return default


def _get_int(name: str, default: int) -> int:
    try:
        return int(_get(name) or default)
    except (TypeError, ValueError):
        return default


def _get_bool(name: str, default: bool) -> bool:
    raw = _get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# Rough price estimates in USD per 1M tokens (input, output).
# These are placeholders — override per model as real pricing is confirmed.
DEFAULT_PRICES: dict[str, tuple[float, float]] = {
    "gpt-5": (1.25, 10.0),
    "gpt-5-mini": (0.25, 2.0),
    "gpt-5-nano": (0.05, 0.40),
    # Embeddings: output rate is 0 (embeddings have no completion tokens).
    "text-embedding-3-small": (0.02, 0.0),
    "text-embedding-3-large": (0.13, 0.0),
}


@dataclass(frozen=True)
class Settings:
    # Database
    database_url: str = field(
        default_factory=lambda: _get(
            "DATABASE_URL",
            "postgresql://ledgerflow:ledgerflow@localhost:5432/ledgerflow",
        )
    )

    # Object storage
    s3_endpoint: str = field(default_factory=lambda: _get("S3_ENDPOINT", "http://localhost:9000"))
    s3_region: str = field(default_factory=lambda: _get("S3_REGION", "us-east-1"))
    s3_access_key: str = field(default_factory=lambda: _get("S3_ACCESS_KEY", "minioadmin"))
    s3_secret_key: str = field(default_factory=lambda: _get("S3_SECRET_KEY", "minioadmin"))
    s3_bucket: str = field(default_factory=lambda: _get("S3_BUCKET", "ledgerflow"))
    s3_force_path_style: bool = field(default_factory=lambda: _get_bool("S3_FORCE_PATH_STYLE", True))

    # LLM
    llm_provider: str = field(default_factory=lambda: _get("LLM_PROVIDER", "mock"))
    openai_api_key: str = field(default_factory=lambda: _get("OPENAI_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _get("LLM_MODEL", "gpt-5-mini"))
    llm_escalation_model: str = field(default_factory=lambda: _get("LLM_ESCALATION_MODEL", "gpt-5"))
    llm_classifier_model: str = field(
        default_factory=lambda: _get("LLM_CLASSIFIER_MODEL", "gpt-5-nano")
    )

    # Embeddings / RAG (MVP 2). Embedding provider defaults to follow LLM_PROVIDER.
    embedding_provider: str = field(
        default_factory=lambda: _get("EMBEDDING_PROVIDER", _get("LLM_PROVIDER", "mock"))
    )
    embedding_model: str = field(
        default_factory=lambda: _get("EMBEDDING_MODEL", "text-embedding-3-small")
    )
    embedding_dim: int = field(default_factory=lambda: _get_int("EMBEDDING_DIM", 1536))
    enable_classification: bool = field(
        default_factory=lambda: _get_bool("ENABLE_CLASSIFICATION", True)
    )
    retrieval_top_k: int = field(default_factory=lambda: _get_int("RETRIEVAL_TOP_K", 5))
    classification_confidence_threshold: float = field(
        default_factory=lambda: _get_float("CLASSIFICATION_CONFIDENCE_THRESHOLD", 0.7)
    )

    # Observability (Langfuse) — optional; disabled unless both keys are set.
    langfuse_public_key: str = field(default_factory=lambda: _get("LANGFUSE_PUBLIC_KEY", ""))
    langfuse_secret_key: str = field(default_factory=lambda: _get("LANGFUSE_SECRET_KEY", ""))
    langfuse_host: str = field(
        default_factory=lambda: _get("LANGFUSE_HOST", "https://cloud.langfuse.com")
    )

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)

    # Worker behaviour
    poll_interval: float = field(default_factory=lambda: _get_float("WORKER_POLL_INTERVAL", 2.0))
    max_attempts: int = field(default_factory=lambda: _get_int("WORKER_MAX_ATTEMPTS", 3))
    confidence_threshold: float = field(
        default_factory=lambda: _get_float("EXTRACTION_CONFIDENCE_THRESHOLD", 0.75)
    )
    max_input_chars: int = field(
        default_factory=lambda: _get_int("EXTRACTION_MAX_INPUT_CHARS", 16000)
    )

    def price_for(self, model: str) -> tuple[float, float] | None:
        return DEFAULT_PRICES.get(model)

    def estimate_cost_usd(self, model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
        price = self.price_for(model)
        if price is None:
            return None
        in_rate, out_rate = price
        return round(
            (prompt_tokens / 1_000_000) * in_rate + (completion_tokens / 1_000_000) * out_rate,
            6,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
