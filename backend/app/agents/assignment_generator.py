"""Agent 3: Assignment Generator Agent — generates structured draft assignments with answer keys."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.models.enums import Difficulty, QuestionType
from app.schemas.assignment import AssignmentCreate
from app.schemas.common import RequestModel
from app.services.inference.gateway import InferenceGateway, Message


class OptionDraft(BaseModel):
    text: str
    is_correct: bool = False


class RubricCriterionDraft(BaseModel):
    name: str
    description: str
    max_points: float


class QuestionDraft(BaseModel):
    question_type: QuestionType
    prompt: str
    points: float = 1.0
    explanation: str | None = None
    options: list[OptionDraft] = Field(default_factory=list)
    reference_answer: str | None = None
    rubric_criteria: list[RubricCriterionDraft] | None = None


class AssignmentDraft(BaseModel):
    """Lightweight LLM-generation schema (avoids Gemini serving-state limits from large bounds/UUID formats)."""

    title: str
    instructions: str | None = None
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    questions: list[QuestionDraft] = Field(default_factory=list)


class AssignmentGenerationRequest(RequestModel):
    topic_id: uuid.UUID | None = None
    topic_title: str = Field(min_length=1, max_length=250)
    grade_level: str = Field(default="Grade 10", max_length=60)
    learning_objectives: list[str] = Field(default_factory=list, max_length=15)
    difficulty: Difficulty = Difficulty.INTERMEDIATE
    question_count: int = Field(default=3, ge=1, le=20)
    document_ids: list[uuid.UUID] | None = None


class AssignmentGeneratorAgent:
    """Generates a structured AssignmentCreate draft; requires teacher approval before publishing."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def generate(
        self,
        req: AssignmentGenerationRequest,
        *,
        evidence_prompt: str = "",
        timeout_s: float = 30.0,
    ) -> tuple[AssignmentCreate, dict]:
        objectives_txt = "\n".join(f"- {o}" for o in req.learning_objectives) or "- Assess understanding of the topic"
        prompt = (
            "You are an expert Assessment Designer for COGNEXA.\n"
            f"Topic: {req.topic_title}\n"
            f"Grade Level: {req.grade_level}\n"
            f"Difficulty: {req.difficulty.value}\n"
            f"Target Question Count: {req.question_count}\n"
            f"Learning Objectives:\n{objectives_txt}\n\n"
            f"{evidence_prompt}\n\n"
            "Generate a balanced assignment with clear prompts, point values, options (for mcq/true_false/multi_select), "
            "and reference answers/rubrics (for short_answer/essay)."
        )
        res = await self._gateway.agenerate_structured(
            [
                Message(role="system", content="Output valid structured assignment JSON matching the schema."),
                Message(role="user", content=prompt),
            ],
            AssignmentDraft,
            timeout_s=timeout_s,
        )
        draft_payload = res.output.model_dump()
        draft_payload["topic_id"] = req.topic_id
        draft_payload["difficulty"] = req.difficulty
        assignment = AssignmentCreate.model_validate(draft_payload)
        usage = {
            "model": res.model,
            "prompt_tokens": res.prompt_tokens,
            "completion_tokens": res.completion_tokens,
            "request_id": res.request_id,
        }
        return assignment, usage
