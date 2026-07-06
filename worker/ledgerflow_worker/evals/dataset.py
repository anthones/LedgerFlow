"""Golden dataset loading for the evaluation harness."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Optional

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "dataset" / "golden.json"


@dataclass
class GoldenCase:
    id: str
    input_text: str
    expected: dict[str, Any] = field(default_factory=dict)
    expected_classification: dict[str, Any] = field(default_factory=dict)
    expected_vendor_rule_vendor: Optional[str] = None
    expected_policy_title: Optional[str] = None
    review_status: str = "approved"
    expected_needs_review: Optional[bool] = None

    @property
    def vendor(self) -> Optional[str]:
        return self.expected.get("vendor")

    def expected_invoice(self) -> dict[str, Any]:
        """The golden invoice shaped like a pipeline extraction (for corpus seeding)."""
        inv = dict(self.expected)
        inv.setdefault("line_items", [])
        return inv


def _from_dict(raw: dict[str, Any]) -> GoldenCase:
    known = {f.name for f in fields(GoldenCase)}
    return GoldenCase(**{k: v for k, v in raw.items() if k in known})


def load_dataset(path: Path | str = DEFAULT_DATASET_PATH) -> list[GoldenCase]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [_from_dict(c) for c in data]
