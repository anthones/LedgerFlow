"""Optional Langfuse tracing.

The whole module degrades gracefully: if Langfuse is not configured (no keys)
or the SDK is not installed, `build_tracer` returns a no-op tracer and the
pipeline runs unchanged. Every call into the real client is wrapped so a
tracing failure can never break document processing.

Traces are structured as:
    process_document (trace)
      ├─ parse            (span)
      ├─ extraction       (generation: model, tokens, cost, confidence)
      └─ classification   (generation: model, tokens, cost, category)
plus scores for confidence / needs-review.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from .config import Settings

logger = logging.getLogger("ledgerflow.tracing")


# --- No-op implementations -------------------------------------------------

class _NoopSpan:
    def __enter__(self) -> "_NoopSpan":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def end(self, **kwargs: Any) -> None:
        return None


class _NoopTrace:
    def span(self, name: str, **kwargs: Any) -> _NoopSpan:
        return _NoopSpan()

    def generation(self, **kwargs: Any) -> None:
        return None

    def score(self, name: str, value: float, **kwargs: Any) -> None:
        return None

    def update(self, **kwargs: Any) -> None:
        return None


class NoopTracer:
    enabled = False

    def trace(self, name: str, **kwargs: Any) -> _NoopTrace:
        return _NoopTrace()

    def flush(self) -> None:
        return None


# --- Langfuse-backed implementations --------------------------------------

class _LangfuseSpan:
    def __init__(self, span: Any):
        self._span = span

    def __enter__(self) -> "_LangfuseSpan":
        return self

    def __exit__(self, *exc: object) -> None:
        self.end()

    def end(self, **kwargs: Any) -> None:
        try:
            self._span.end(**kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse span.end failed: %s", exc)


class _LangfuseTrace:
    def __init__(self, trace: Any):
        self._trace = trace

    def span(self, name: str, **kwargs: Any) -> Any:
        try:
            return _LangfuseSpan(self._trace.span(name=name, **kwargs))
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse span create failed: %s", exc)
            return _NoopSpan()

    def generation(self, **kwargs: Any) -> None:
        try:
            self._trace.generation(**kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse generation failed: %s", exc)

    def score(self, name: str, value: float, **kwargs: Any) -> None:
        try:
            self._trace.score(name=name, value=value, **kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse score failed: %s", exc)

    def update(self, **kwargs: Any) -> None:
        try:
            self._trace.update(**kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse trace.update failed: %s", exc)


class LangfuseTracer:
    enabled = True

    def __init__(self, client: Any):
        self._client = client

    def trace(self, name: str, **kwargs: Any) -> Any:
        try:
            return _LangfuseTrace(self._client.trace(name=name, **kwargs))
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse trace create failed: %s", exc)
            return _NoopTrace()

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception as exc:  # noqa: BLE001
            logger.debug("langfuse flush failed: %s", exc)


Tracer = NoopTracer  # structural type alias for annotations


def build_tracer(settings: Settings) -> "NoopTracer | LangfuseTracer":
    if not settings.langfuse_enabled:
        return NoopTracer()
    try:
        from langfuse import Langfuse  # lazy import

        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
        logger.info("Langfuse tracing enabled (host=%s)", settings.langfuse_host)
        return LangfuseTracer(client)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Langfuse unavailable (%s); tracing disabled", exc)
        return NoopTracer()


def token_usage(prompt_tokens: int, completion_tokens: int) -> dict[str, Any]:
    """Langfuse-style usage payload."""
    return {
        "input": prompt_tokens,
        "output": completion_tokens,
        "total": prompt_tokens + completion_tokens,
        "unit": "TOKENS",
    }
