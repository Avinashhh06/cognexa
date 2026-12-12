"""Workflow 2: Adaptive Curriculum Generation LangGraph workflow (RAG + Quality Gate + Draft)."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.adapters import RagServiceClientAdapter
from app.agents.curriculum_planner import CurriculumGenerationRequest, CurriculumPlannerAgent
from app.schemas.curriculum import CurriculumCreate
from app.services.inference.gateway import InferenceGateway


class CurriculumGenState(TypedDict, total=False):
    request: CurriculumGenerationRequest
    evidence_prompt: str
    citations: list[dict[str, Any]]
    curriculum: CurriculumCreate
    usage: dict[str, Any]
    validation_errors: list[str]
    status: str


def build_curriculum_generation_workflow(gateway: InferenceGateway, rag_client: RagServiceClientAdapter | None = None):
    planner = CurriculumPlannerAgent(gateway)

    async def retrieve_evidence(state: CurriculumGenState) -> CurriculumGenState:
        req = state["request"]
        if rag_client is None:
            return {"evidence_prompt": "", "citations": []}
        query = f"{req.subject_name} {req.grade_level} {' '.join(req.learning_objectives)} {req.syllabus_notes[:300]}"
        doc_ids = [str(d) for d in req.document_ids] if req.document_ids else None
        ctx = await rag_client.retrieve_grounded(query=query.strip(), subject=req.subject_name, document_ids=doc_ids, top_k=6)
        if not ctx.passages:
            return {"evidence_prompt": "", "citations": []}
        return {
            "evidence_prompt": rag_client.format_safe_evidence(ctx),
            "citations": [c.model_dump() for c in ctx.citations],
        }

    async def generate_curriculum(state: CurriculumGenState) -> CurriculumGenState:
        curriculum, usage = await planner.plan(
            state["request"],
            evidence_prompt=state.get("evidence_prompt", ""),
        )
        return {"curriculum": curriculum, "usage": usage}

    def validate_curriculum(state: CurriculumGenState) -> CurriculumGenState:
        cur = state["curriculum"]
        errs: list[str] = []
        if not cur.chapters:
            errs.append("Curriculum must contain at least one chapter.")
        for ch in cur.chapters:
            if not ch.topics:
                errs.append(f"Chapter '{ch.title}' must contain at least one topic.")
        return {"validation_errors": errs, "status": "draft_ready" if not errs else "failed"}

    g = StateGraph(CurriculumGenState)
    g.add_node("retrieve_evidence", retrieve_evidence)
    g.add_node("generate_curriculum", generate_curriculum)
    g.add_node("validate_curriculum", validate_curriculum)
    g.add_edge(START, "retrieve_evidence")
    g.add_edge("retrieve_evidence", "generate_curriculum")
    g.add_edge("generate_curriculum", "validate_curriculum")
    g.add_edge("validate_curriculum", END)
    return g.compile()


async def run_curriculum_generation(
    req: CurriculumGenerationRequest,
    *,
    gateway: InferenceGateway,
    rag_client: RagServiceClientAdapter | None = None,
) -> CurriculumGenState:
    graph = build_curriculum_generation_workflow(gateway, rag_client)
    return await graph.ainvoke({"request": req}, config={"recursion_limit": 15})
