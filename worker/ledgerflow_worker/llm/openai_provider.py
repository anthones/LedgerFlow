"""OpenAI-backed provider.

The `openai` package is imported lazily so the worker can run in `mock` mode
with the dependency absent or no API key configured.
"""

from __future__ import annotations

from typing import Optional

from .base import LLMProvider, LLMResponse


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is required for the openai provider. "
                "Set it or use LLM_PROVIDER=mock."
            )
        from openai import OpenAI  # lazy import

        self._client = OpenAI(api_key=api_key)

    def complete_json(self, *, system: str, user: str, model: str) -> LLMResponse:
        # response_format=json_object nudges the model to emit valid JSON.
        # Some newer/reasoning models reject non-default params, so we degrade
        # gracefully if the first attempt is rejected.
        kwargs = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            resp = self._client.chat.completions.create(**kwargs)
        except Exception:
            kwargs.pop("response_format", None)
            resp = self._client.chat.completions.create(**kwargs)

        text = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0
        raw: Optional[dict] = None
        try:
            raw = resp.model_dump()
        except Exception:
            raw = None
        return LLMResponse(
            text=text,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw=raw,
        )
