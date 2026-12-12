"""Workflow 3: Assignment Generation LangGraph workflow (RAG + Quality Check + Draft)."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.adapters import RagServiceClientAdapter
from app.agents.assignment_generator import AssignmentGenerationRequest, AssignmentGeneratorAgent
from app.schemas.assignment import AssignmentCreate
from app.services.inference.gateway import InferenceGateway


class AssignmentGenState(TypedDict, total=False):
    request: AssignmentGenerationRequest
    evidence_prompt: str
    citations: list[dict[str, Any]]
    assignment: AssignmentCreate
    usage: dict[str, Any]
    validation_errors: list[str]
    status: str


def build_assignment_generation_workflow(gateway: InferenceGateway, rag_client: RagServiceClientAdapter | None = None):
    generator = AssignmentGeneratorAgent(gateway)

    async def retrieve_evidence(state: AssignmentGenState) -> AssignmentGenState:
        req = state["request"]
        if rag_client is None:
            return {"evidence_prompt": "", "citations": []}
        query = f"{req.topic_title} {req.grade_level} {' '.join(req.learning_objectives)}"
        doc_ids = [str(d) for d in req.document_ids] if req.document_ids else None
        ctx = await rag_client.retrieve_grounded(query=query.strip(), topic=req.topic_title, document_ids=doc_ids, top_k=6)
        if not ctx.passages:
            return {"evidence_prompt": "", "citations": []}
        return {
            "evidence_prompt": rag_client.format_safe_evidence(ctx),
            "citations": [c.model_dump() for c in ctx.citations],
        }

    async def generate_assignment(state: AssignmentGenState) -> AssignmentGenState:
        assignment, usage = await generator.generate(
            state["request"],
            evidence_prompt=state.get("evidence_prompt", ""),
        )
        return {"assignment": assignment, "usage": usage}

    def validate_assignment(state: AssignmentGenState) -> AssignmentGenState:
        asgn = state["assignment"]
        errs: list[str] = []
        if not asgn.questions:
            errs.append("Assignment must contain at least one question.")
        for q in asgn.questions:
            if q.question_type in ("mcq", "multi_select", "true_false") and not any(o.is_correct for o in q.options):
                errs.append(f"Question '{q.prompt[:40]}' has no correct option marked.")
        return {"validation_errors": errs, "status": "draft_ready" if not errs else "failed"}

    g = StateGraph(AssignmentGenState)
    g.add_node("retrieve_evidence", retrieve_evidence)
    g.add_node("generate_assignment", generate_assignment)
    g.add_node("validate_assignment", validate_assignment)
    g.add_edge(START, "retrieve_evidence")
    g.add_edge("retrieve_evidence", "generate_assignment")
    g.add_edge("generate_assignment", "validate_assignment")
    g.add_edge("validate_assignment", END)
    return g.compile()


async def run_assignment_generation(
    req: AssignmentGenerationRequest,
    *,
    gateway: InferenceGateway,
    rag_client: RagServiceClientAdapter | None = None,
) -> AssignmentGenState:
    graph = build_assignment_generation_workflow(gateway, rag_client)
    return await graph.ainvoke({"request": req}, config={"recursion_limit": 15})
