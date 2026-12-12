"""Agent 2: Curriculum Planner Agent — generates structured draft curricula grounded in RAG evidence."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.models.enums import Difficulty
from app.schemas.common import RequestModel
from app.schemas.curriculum import CurriculumCreate
from app.services.inference.gateway import InferenceGateway, Message


class TopicDraft(BaseModel):
    title: str
    description: str | None = None
    estimated_minutes: int | None = None
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    outcomes: list[str] = Field(default_factory=list)


class ChapterDraft(BaseModel):
    title: str
    summary: str | None = None
    topics: list[TopicDraft] = Field(default_factory=list)


class CurriculumDraft(BaseModel):
    """Lightweight LLM-generation schema (avoids Gemini serving-state limits from large bounds/UUID formats)."""

    title: str
    description: str | None = None
    chapters: list[ChapterDraft] = Field(default_factory=list)


class CurriculumGenerationRequest(RequestModel):
    subject_id: uuid.UUID
    subject_name: str = Field(min_length=1, max_length=150)
    grade_level: str = Field(default="Grade 10", max_length=60)
    syllabus_notes: str = Field(default="", max_length=4000)
    learning_objectives: list[str] = Field(default_factory=list, max_length=20)
    document_ids: list[uuid.UUID] | None = None


class CurriculumPlannerAgent:
    """Generates a structured CurriculumCreate draft; never auto-approves or writes DB directly."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def plan(
        self,
        req: CurriculumGenerationRequest,
        *,
        evidence_prompt: str = "",
        timeout_s: float = 30.0,
    ) -> tuple[CurriculumCreate, dict]:
        objectives_txt = "\n".join(f"- {o}" for o in req.learning_objectives) or "- Cover core foundational concepts"
        prompt = (
            "You are an expert Curriculum Planner for COGNEXA.\n"
            f"Subject: {req.subject_name}\n"
            f"Grade Level: {req.grade_level}\n"
            f"Syllabus Notes: {req.syllabus_notes or 'None provided'}\n"
            f"Learning Objectives:\n{objectives_txt}\n\n"
            f"{evidence_prompt}\n\n"
            "Generate a structured, logically sequenced curriculum with chapters, topics, and learning outcomes "
            "(with Bloom levels: remember, understand, apply, analyze, evaluate, create)."
        )
        res = await self._gateway.agenerate_structured(
            [
                Message(role="system", content="Output valid structured curriculum JSON matching the schema."),
                Message(role="user", content=prompt),
            ],
            CurriculumDraft,
            timeout_s=timeout_s,
        )
        draft_payload = res.output.model_dump()
        draft_payload["subject_id"] = req.subject_id
        curriculum = CurriculumCreate.model_validate(draft_payload)
        usage = {
            "model": res.model,
            "prompt_tokens": res.prompt_tokens,
            "completion_tokens": res.completion_tokens,
            "request_id": res.request_id,
        }
        return curriculum, usage
