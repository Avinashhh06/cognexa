"""Reference cohort = percentile tables built from the REAL xAPI-Edu-Data benchmark.

Used only to put a learner's engagement counters in context ("where does 40 resource visits sit in this cohort").
It holds aggregates, never per-student rows. Rebuild with scripts/build_reference.py.
"""
from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path

from .dataset import ENGAGEMENT_COLS

REFERENCE_PATH = Path(__file__).resolve().parents[2] / "data" / "xapi_edu" / "artifacts" / "reference_cohort.json"


class ReferenceCohort:
    def __init__(self, sorted_values: dict[str, list[int]], meta: dict):
        missing = set(ENGAGEMENT_COLS) - set(sorted_values)
        if missing:
            raise ValueError(f"reference missing {missing}")
        self._v, self.meta = sorted_values, meta

    @property
    def name(self) -> str:
        return self.meta["name"]

    def percentile(self, feature: str, value: float) -> float:
        """Mid-rank percentile in [0,100]."""
        arr = self._v[feature]
        lo, hi = bisect_left(arr, value), bisect_right(arr, value)
        return round(100.0 * (lo + hi) / 2 / len(arr), 2)


@lru_cache(maxsize=1)
def load_reference(path: str | None = None) -> ReferenceCohort:
    p = Path(path) if path else REFERENCE_PATH
    if not p.exists():
        raise FileNotFoundError(f"{p} missing; run `python scripts/build_reference.py`")
    d = json.loads(p.read_text())
    return ReferenceCohort(d["sorted_values"], d["meta"])
