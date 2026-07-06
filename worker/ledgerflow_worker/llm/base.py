"""LLM provider abstraction.

Providers only return raw text (expected to be JSON). Parsing, schema
validation, retries and confidence scoring all live in the extraction layer —
providers stay dumb and swappable.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class LLMResponse:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw: Optional[dict[str, Any]] = None


class LLMProvider(abc.ABC):
    name: str

    @abc.abstractmethod
    def complete_json(self, *, system: str, user: str, model: str) -> LLMResponse:
        """Return a completion whose text is expected to be a JSON object."""
        raise NotImplementedError
