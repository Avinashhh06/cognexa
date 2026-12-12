"""Evaluation dataset schema + relevance resolution. Datasets MUST say whether they are synthetic."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Sequence

from pydantic import BaseModel, Field

from ..models import ChildChunk

_norm = lambda s: re.sub(r"\s+", " ", s).strip().lower()


class ExpectedCitation(BaseModel):
    source_name: str
    section_heading: str | None = None


class EvalExample(BaseModel):
    question: str
    ground_truth: str
    relevant_documents: list[str]          # source_name values
    relevant_evidence: list[str]           # verbatim snippets that must appear in a relevant chunk
    expected_citations: list[ExpectedCitation] = Field(default_factory=list)
    synthetic: bool = True


def load_jsonl(path: str | Path) -> list[EvalExample]:
    return [EvalExample.model_validate_json(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def resolve_relevant_chunks(ex: EvalExample, children: Sequence[ChildChunk]) -> set[str]:
    """Chunk ids whose text contains any evidence snippet (restricted to the listed documents). Empty set = the
    evidence does not sit inside a single chunk (split by chunker) -> caller must report it as UNRESOLVED."""
    ev = [_norm(e) for e in ex.relevant_evidence]
    return {c.chunk_id for c in children if c.source_name in ex.relevant_documents and any(e in _norm(c.content) for e in ev)}
