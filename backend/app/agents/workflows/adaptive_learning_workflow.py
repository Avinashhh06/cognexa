"""LangGraph workflow: adaptive learning.

authorize -> load_snapshot -> load_evidence -> profile -> (llm_enabled?) elaborate -> safety -> finalize
Bounded loops: elaboration is attempted at most `max_llm_attempts` times; any failure falls back to the deterministic report.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.adaptive_learning.schemas import AdaptiveReport, LearnerSnapshot, MasteryEvidence
from app.agents.contracts import AccessPolicy, AssessmentEvidenceRepository, LearnerSnapshotRepository, LLMGateway
from app.agents.learner_profiler import LearnerProfilerAgent
from app.agents.quality_safety import LLMElaboration, check_elaboration, check_report

log = logging.getLogger(__name__)


class AdaptiveState(TypedDict, total=False):
    requester_id: str
    learner_id: str
    topic_id: str | None
    use_llm: bool
    snapshot: LearnerSnapshot | None
    evidence: list[MasteryEvidence]
    report: AdaptiveReport
    elaboration: LLMElaboration | None
    llm_attempts: int
    violations: list[str]
    status: Literal["ok", "forbidden", "not_found", "invalid_report", "degraded"]
    warnings: list[str]
    error: str | None


@dataclass
class AdaptiveDeps:
    access: AccessPolicy
    snapshots: LearnerSnapshotRepository
    evidence: AssessmentEvidenceRepository
    llm: LLMGateway | None = None
    use_model: bool = True
    max_llm_attempts: int = 2
    llm_timeout_s: float = 20.0
    repo_timeout_s: float = 10.0


def _prompt(report: AdaptiveReport, feedback: list[str]) -> str:
    # data minimisation: only codes, rule text and numeric evidence. No ids, no demographics.
    lines = [f"- code={r.code}; action={r.action}; evidence={'; '.join(r.evidence)}" for r in report.recommendations]
    fb = ("\nPrevious output was rejected: " + "; ".join(feedback)) if feedback else ""
    return ("Rewrite each recommendation as one supportive sentence (max 300 chars) for a learner. Use ONLY the facts and numbers "
            "given. Do not mention mastery, grades, outcomes, demographics or other people. Return JSON {items:[{code,text}]}.\n"
            + "\n".join(lines) + fb)


def build_adaptive_learning_graph(deps: AdaptiveDeps):
    agent = LearnerProfilerAgent(use_model=deps.use_model)

    async def authorize(st: AdaptiveState) -> AdaptiveState:
        try:
            ok = await asyncio.wait_for(deps.access.can_view_learner(st["requester_id"], st["learner_id"]), deps.repo_timeout_s)
        except Exception as e:  # fail closed
            log.warning("access check failed: %s", type(e).__name__)
            return {"status": "forbidden", "error": "access check unavailable"}
        return {} if ok else {"status": "forbidden", "error": "not permitted"}

    async def load_snapshot(st: AdaptiveState) -> AdaptiveState:
        snap = await asyncio.wait_for(deps.snapshots.get_snapshot(st["learner_id"]), deps.repo_timeout_s)
        if snap is None:
            return {"status": "not_found", "error": "no engagement snapshot"}
        if snap.learner_id != st["learner_id"]:
            return {"status": "forbidden", "error": "snapshot/learner mismatch"}
        return {"snapshot": snap}

    async def load_evidence(st: AdaptiveState) -> AdaptiveState:
        topics = [st["topic_id"]] if st.get("topic_id") else None
        ev = await asyncio.wait_for(deps.evidence.list_evidence(st["learner_id"], topics), deps.repo_timeout_s)
        return {"evidence": [e for e in ev if e.learner_id == st["learner_id"]]}  # belt and braces

    async def profile(st: AdaptiveState) -> AdaptiveState:
        report = agent.run(st["snapshot"], st.get("evidence"), st.get("topic_id"))
        bad = check_report(report)
        if bad:
            return {"status": "invalid_report", "violations": bad, "error": "report failed safety invariants"}
        return {"report": report, "llm_attempts": 0, "violations": [], "status": "ok"}

    async def elaborate(st: AdaptiveState) -> AdaptiveState:
        n = st.get("llm_attempts", 0) + 1
        try:
            el = await deps.llm.generate_structured(prompt=_prompt(st["report"], st.get("violations", [])),
                                                    response_model=LLMElaboration, timeout_s=deps.llm_timeout_s)
        except Exception as e:
            log.warning("llm elaboration failed: %s", type(e).__name__)
            return {"llm_attempts": n, "elaboration": None, "violations": [f"llm error: {type(e).__name__}"]}
        return {"llm_attempts": n, "elaboration": el, "violations": []}

    async def safety(st: AdaptiveState) -> AdaptiveState:
        el = st.get("elaboration")
        if el is None:
            return {}
        return {"violations": check_elaboration(st["report"], el)}

    async def finalize(st: AdaptiveState) -> AdaptiveState:
        el, report, warnings = st.get("elaboration"), st["report"], list(st.get("warnings", []))
        if st.get("use_llm") and deps.llm is not None:
            if el is not None and not st.get("violations"):
                by = {i.code: i.text for i in el.items}
                for r in report.recommendations:
                    if r.code in by:
                        r.llm_elaboration, r.llm_provenance = by[r.code], "llm_generated"
            else:
                warnings.append("LLM elaboration omitted; deterministic recommendations returned. " + "; ".join(st.get("violations", [])))
                return {"status": "degraded", "report": report, "warnings": warnings}
        return {"status": "ok", "report": report, "warnings": warnings}

    def after_gate(st: AdaptiveState) -> str:
        return "stop" if st.get("status") in ("forbidden", "not_found", "invalid_report") else "go"

    def after_profile(st: AdaptiveState) -> str:
        if st.get("status") == "invalid_report":
            return "stop"
        return "elaborate" if st.get("use_llm") and deps.llm is not None else "finalize"

    def after_safety(st: AdaptiveState) -> str:
        if st.get("violations") and st.get("llm_attempts", 0) < deps.max_llm_attempts:
            return "retry"
        return "finalize"

    g = StateGraph(AdaptiveState)
    for name, fn in [("authorize", authorize), ("load_snapshot", load_snapshot), ("load_evidence", load_evidence), ("profile", profile),
                     ("elaborate", elaborate), ("safety", safety), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "authorize")
    g.add_conditional_edges("authorize", after_gate, {"go": "load_snapshot", "stop": END})
    g.add_conditional_edges("load_snapshot", after_gate, {"go": "load_evidence", "stop": END})
    g.add_edge("load_evidence", "profile")
    g.add_conditional_edges("profile", after_profile, {"elaborate": "elaborate", "finalize": "finalize", "stop": END})
    g.add_edge("elaborate", "safety")
    g.add_conditional_edges("safety", after_safety, {"retry": "elaborate", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


async def run_adaptive_learning(deps: AdaptiveDeps, *, requester_id: str, learner_id: str, topic_id: str | None = None, use_llm: bool = False) -> AdaptiveState:
    graph = build_adaptive_learning_graph(deps)
    return await graph.ainvoke({"requester_id": requester_id, "learner_id": learner_id, "topic_id": topic_id, "use_llm": use_llm,
                                "warnings": []}, {"recursion_limit": 25})
