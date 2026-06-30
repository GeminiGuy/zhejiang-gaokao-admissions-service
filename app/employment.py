from __future__ import annotations

from collections import Counter
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .db import Database


HEAT_SCORE = {
    "上升": 100.0,
    "稳定": 70.0,
    "波动": 50.0,
    "下降": 20.0,
    "证据不足": None,
}


class EmploymentEvaluator:
    def __init__(self, database: Database) -> None:
        self.database = database

    def evaluate(self, major_name: str, current_year: int) -> dict[str, Any]:
        evidence = self.database.employment_evidence(major_name, current_year - 4)
        # Two rows from the same URL count as one source, preventing a single report
        # from masquerading as independent confirmation.
        unique_by_source: dict[str, dict[str, Any]] = {}
        for item in evidence:
            unique_by_source[canonical_source_url(item["source_url"])] = item
        unique = list(unique_by_source.values())
        directions = Counter(item["direction"] for item in unique)

        if len(unique) < 2:
            label = "证据不足"
        elif directions["positive"] >= 2 and directions["negative"] == 0:
            label = "上升"
        elif directions["negative"] >= 2 and directions["positive"] == 0:
            label = "下降"
        elif directions["positive"] and directions["negative"]:
            label = "波动"
        else:
            label = "稳定"

        return {
            "label": label,
            "score": HEAT_SCORE[label],
            "evidence_count": len(unique),
            "evidence": unique,
            "warning": "就业证据不足，未参与排序" if label == "证据不足" else None,
        }


def canonical_source_url(value: str) -> str:
    parts = urlsplit(value)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
