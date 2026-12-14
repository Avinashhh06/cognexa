"""Workflow 7: Module Summary LangGraph workflow (Optional RAG + Grounded Module Summary)."""
from __future__ import annotations

import logging
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.adapters import RagServiceClientAdapter
from app.agents.module_summary import ModuleSummaryAgent, ModuleSummaryInput, ModuleSummaryResult
from app.rag.models import GroundedContext
from app.services.inference.gateway import InferenceGateway

log = logging.getLogger("cognexa.workflows.module_summary")


class ModuleSummaryState(TypedDict, total=False):
    input: ModuleSummaryInput
    context: GroundedContext | None
    result: ModuleSummaryResult
    usage: dict[str, Any]
    status: str


def build_module_summary_workflow(gateway: InferenceGateway, rag_client: RagServiceClientAdapter | None = None):
    agent = ModuleSummaryAgent(gateway)

    async def retrieve_context(state: ModuleSummaryState) -> ModuleSummaryState:
        req = state["input"]
        if rag_client is None:
            return {"context": None}
        query = f"{req.module_title} {' '.join(req.topics[:5])} {req.module_content[:250]}".strip()
        try:
            ctx = await rag_client.retrieve_grounded(
                query=query,
                subject=req.subject_name,
                topic=req.module_title,
                document_ids=req.document_ids,
                top_k=5,
            )
            return {"context": ctx}
        except Exception as exc:
            log.warning("module_summary_rag_unavailable module_id=%s err=%s", req.module_id, type(exc).__name__)
            return {"context": None}

    async def summarize_module(state: ModuleSummaryState) -> ModuleSummaryState:
        result, usage = await agent.summarize(
            state["input"],
            context=state.get("context"),
        )
        return {"result": result, "usage": usage, "status": result.status}

    g = StateGraph(ModuleSummaryState)
    g.add_node("retrieve_context", retrieve_context)
    g.add_node("summarize_module", summarize_module)
    g.add_edge(START, "retrieve_context")
    g.add_edge("retrieve_context", "summarize_module")
    g.add_edge("summarize_module", END)
    return g.compile()


async def run_module_summary(
    req: ModuleSummaryInput,
    *,
    gateway: InferenceGateway,
    rag_client: RagServiceClientAdapter | None = None,
) -> ModuleSummaryState:
    graph = build_module_summary_workflow(gateway, rag_client)
    return await graph.ainvoke({"input": req}, config={"recursion_limit": 10})
