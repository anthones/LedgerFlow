"""PyMuPDF-backed parser: converts PDFs (and image files) into the text IR.

Note: image files without a text layer will yield empty text in MVP 1. An OCR
fallback (e.g. Tesseract via PyMuPDF's `get_textpage_ocr`, or a dedicated OCR
service) can be added behind the same `Parser` interface later.
"""

from __future__ import annotations

import fitz  # PyMuPDF

from .base import ParsedDocument, ParsedPage

_IMAGE_TYPES = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/tiff": "tiff",
    "image/bmp": "bmp",
}


def _detect_filetype(content_type: str, filename: str) -> str:
    ct = (content_type or "").lower()
    if "pdf" in ct or filename.lower().endswith(".pdf"):
        return "pdf"
    if ct in _IMAGE_TYPES:
        return _IMAGE_TYPES[ct]
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext or "pdf"


class PyMuPDFParser:
    name = "pymupdf"

    def parse(self, data: bytes, *, content_type: str, filename: str) -> ParsedDocument:
        filetype = _detect_filetype(content_type, filename)
        pages: list[ParsedPage] = []
        with fitz.open(stream=data, filetype=filetype) as doc:
            for index, page in enumerate(doc):
                text = page.get_text("text") or ""
                pages.append(ParsedPage(index=index, text=text.strip()))
        return ParsedDocument(parser=self.name, pages=pages)


def get_parser(content_type: str, filename: str) -> PyMuPDFParser:
    """Factory hook. MVP 1 always returns PyMuPDF; extend to route by type."""
    return PyMuPDFParser()
