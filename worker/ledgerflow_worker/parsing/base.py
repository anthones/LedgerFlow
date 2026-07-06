"""Parser interface + intermediate representation (IR).

Design principle (per project decision): the parser's only job is to turn a
file into a *stable, inspectable* text representation. It does NOT understand
invoices — that belongs to the LLM extraction layer. Because everything hides
behind `Parser`, the PyMuPDF backend can later be swapped for Unstructured,
MinerU, or an OCR pipeline without touching the rest of the system.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ParsedPage:
    index: int
    text: str


@dataclass
class ParsedDocument:
    parser: str
    pages: list[ParsedPage] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages).strip()

    @property
    def char_count(self) -> int:
        return sum(len(p.text) for p in self.pages)

    def to_ir(self) -> dict[str, Any]:
        """Serialisable IR persisted to `document_parses.ir`."""
        return {
            "parser": self.parser,
            "page_count": self.page_count,
            "char_count": self.char_count,
            "pages": [{"index": p.index, "text": p.text} for p in self.pages],
        }


@runtime_checkable
class Parser(Protocol):
    name: str

    def parse(self, data: bytes, *, content_type: str, filename: str) -> ParsedDocument: ...
