"""Quality & Safety agent: deterministic validators for rule-derived reports and LLM elaborations.

Pure functions, no LLM. Guardrails AI / DeepEval are NOT wired here (not installed in this repo yet); see docs.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.adaptive_learning.schemas import AdaptiveReport

MAX_TEXT = 400

# demographics / protected attributes that must never appear in learner-facing generated text
_SENSITIVE = re.compile(r"\b(gender|males?|females?|boys?|girls?|men|women|nationality|national origin|born in|religio\w*|kuwait\w*|jordan\w*|"
                        r"palestin\w*|iraq\w*|lebanon|lebanese|syria\w*|egypt\w*|tunisia\w*|libya\w*|saudi|iranian|moroccan|parent satisfaction)\b", re.I)
_PREDICTION = re.compile(r"\b(will (fail|pass|get|score|achieve)|going to (fail|pass)|guaranteed|destined|predicted grade|your grade will)\b", re.I)
_MASTERY = re.compile(r"\b(has|have|had|already) (mastered|learned|understood)\b|\bmaster(y|ed) of\b|\bknows? the (topic|material)\b|\bunderstands? (the )?(topic|concepts?)\b", re.I)
_LABEL = re.compile(r"\b(lazy|weak student|slow learner|unmotivated|stupid|hopeless)\b", re.I)


class ElaborationItem(BaseModel):
    code: str = Field(max_length=64)
    text: str = Field(max_length=2000)


class LLMElaboration(BaseModel):
    items: list[ElaborationItem] = Field(max_length=12)


def check_elaboration(report: AdaptiveReport, el: LLMElaboration, other_learner_ids: set[str] | None = None) -> list[str]:
    """Return violations (empty = pass)."""
    v: list[str] = []
    allowed = {r.code: r for r in report.recommendations}
    has_evidence = any(p.mastery_estimate is not None and p.status in ("developing", "established") for p in report.topic_progress)
    seen: set[str] = set()
    for it in el.items:
        if it.code not in allowed:
            v.append(f"unknown recommendation code {it.code!r}"); continue
        if it.code in seen:
            v.append(f"duplicate elaboration for {it.code}")
        seen.add(it.code)
        t = it.text
        if len(t) > MAX_TEXT:
            v.append(f"{it.code}: text too long")
        if _SENSITIVE.search(t):
            v.append(f"{it.code}: sensitive attribute referenced")
        if _PREDICTION.search(t):
            v.append(f"{it.code}: unsupported outcome prediction")
        if _MASTERY.search(t) and not has_evidence:
            v.append(f"{it.code}: mastery claim without assessment evidence")
        if _LABEL.search(t):
            v.append(f"{it.code}: labelling language")
        if report.learner_id in t:
            v.append(f"{it.code}: leaks learner id")
        for oid in (other_learner_ids or set()):
            if oid and oid in t:
                v.append(f"{it.code}: references another learner")
        allowed_nums = set(re.findall(r"\d+(?:\.\d+)?", " ".join(allowed[it.code].evidence + [allowed[it.code].action, allowed[it.code].rationale])))
        for n in re.findall(r"\d+(?:\.\d+)?", t):
            if n not in allowed_nums:
                v.append(f"{it.code}: number {n} not in evidence"); break
    return v


def check_report(report: AdaptiveReport) -> list[str]:
    """Structural invariants of the deterministic report."""
    v = []
    has_evidence = any(p.mastery_estimate is not None and p.status in ("developing", "established") for p in report.topic_progress)
    if not has_evidence and report.difficulty.basis != "default_pending_diagnostic":
        v.append("difficulty set from topic evidence that does not exist")
    if not has_evidence and any(r.code in ("CHALLENGE_EXTENSION", "GAP_REVIEW") for r in report.recommendations):
        v.append("topic-level recommendation without topic evidence")
    if report.pace.pace == "accelerated" and not has_evidence:
        v.append("acceleration without topic evidence")
    if report.origin.value == "synthetic_demo" and any(r.provenance.value != "derived_deterministic" for r in report.recommendations):
        v.append("unexpected provenance on demo report")
    if not report.limitations:
        v.append("limitations missing")
    return v
