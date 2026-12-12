"""Workflow 6: AI Tutoring LangGraph workflow (RAG evidence check -> grounded reply -> citation validation)."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.adapters import RagServiceClientAdapter
from app.agents.ai_tutor import AITutorAgent, TutorReply
from app.rag.models import GroundedContext
from app.services.inference.gateway import InferenceGateway


class TutoringState(TypedDict, total=False):
    question: str
    subject: str | None
    topic: str | None
    document_ids: list[str] | None
    grade_level: str | None
    context: GroundedContext
    reply: TutorReply
    usage: dict[str, Any]
    status: str


def build_ai_tutoring_workflow(gateway: InferenceGateway, rag_client: RagServiceClientAdapter):
    tutor = AITutorAgent(gateway)

    async def retrieve_evidence(state: TutoringState) -> TutoringState:
        ctx = await rag_client.retrieve_grounded(
            query=state["question"],
            subject=state.get("subject"),
            topic=state.get("topic"),
            document_ids=state.get("document_ids"),
            top_k=6,
        )
        return {"context": ctx}

    async def generate_reply(state: TutoringState) -> TutoringState:
        reply, usage = await tutor.reply(
            question=state["question"],
            context=state["context"],
            grade_level=state.get("grade_level"),
        )
        return {
            "reply": reply,
            "usage": usage,
            "status": "answered" if reply.sufficient_evidence else "insufficient_evidence",
        }

    g = StateGraph(TutoringState)
    g.add_node("retrieve_evidence", retrieve_evidence)
    g.add_node("generate_reply", generate_reply)
    g.add_edge(START, "retrieve_evidence")
    g.add_edge("retrieve_evidence", "generate_reply")
    g.add_edge("generate_reply", END)
    return g.compile()


async def run_ai_tutoring(
    *,
    question: str,
    gateway: InferenceGateway,
    rag_client: RagServiceClientAdapter,
    subject: str | None = None,
    topic: str | None = None,
    document_ids: list[str] | None = None,
    grade_level: str | None = None,
) -> TutoringState:
    graph = build_ai_tutoring_workflow(gateway, rag_client)
    return await graph.ainvoke(
        {
            "question": question,
            "subject": subject,
            "topic": topic,
            "document_ids": document_ids,
            "grade_level": grade_level,
        },
        config={"recursion_limit": 15},
    )
