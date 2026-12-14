"""Deterministic Mock Inference Gateway for local development and tests (LLM_PROVIDER=mock)."""
from __future__ import annotations

import hashlib
import math
import uuid
from typing import Any, Callable, Sequence, TypeVar, get_args, get_origin

from pydantic import BaseModel

from app.services.inference.gateway import (
    EmbeddingResult,
    GenerationResult,
    Message,
    StructuredResult,
    ToolSpec,
)

T = TypeVar("T", bound=BaseModel)


def _deterministic_embedding(text: str, dim: int = 1536) -> list[float]:
    """Produce a deterministic L2-normalized vector from text."""
    vec: list[float] = []
    seed = text.encode("utf-8", errors="replace")
    counter = 0
    while len(vec) < dim:
        digest = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        for i in range(0, len(digest), 2):
            if len(vec) >= dim:
                break
            val = int.from_bytes(digest[i : i + 2], "big", signed=True) / 32768.0
            vec.append(val)
        counter += 1
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _build_mock_model(schema: type[T], prompt_text: str) -> T:
    """Construct a schema-valid Pydantic instance for known COGNEXA schemas or generic models."""
    name = schema.__name__

    if name in ("CurriculumCreate", "CurriculumDraft"):
        payload: dict[str, Any] = {
            "title": "Adaptive Foundations Curriculum",
            "description": "Structured curriculum generated in mock mode from provided objectives.",
            "chapters": [
                {
                    "title": "Core Concepts & Principles",
                    "summary": "Foundational chapter covering core terminology and problem solving.",
                    "topics": [
                        {
                            "title": "Fundamental Principles",
                            "description": "Introduction to core concepts and terminology.",
                            "estimated_minutes": 45,
                            "difficulty": "beginner",
                            "outcomes": ["Explain core principles with concrete examples."],
                        },
                        {
                            "title": "Applied Problem Solving",
                            "description": "Applying principles to structured problems.",
                            "estimated_minutes": 60,
                            "difficulty": "intermediate",
                            "outcomes": ["Solve multi-step problems accurately."],
                        },
                    ],
                }
            ],
        }
        if name == "CurriculumCreate":
            payload["subject_id"] = str(uuid.uuid4())
        return schema.model_validate(payload)

    if name in ("AssignmentCreate", "AssignmentDraft"):
        return schema.model_validate(
            {
                "title": "Topic Mastery Check",
                "instructions": "Answer all questions carefully. Show reasoning for short answers.",
                "difficulty": "intermediate",
                "questions": [
                    {
                        "question_type": "mcq",
                        "prompt": "Which statement best describes the core concept?",
                        "points": 5.0,
                        "options": [
                            {"text": "It connects foundational principles to evidence.", "is_correct": True},
                            {"text": "It ignores observed evidence.", "is_correct": False},
                            {"text": "It applies only without context.", "is_correct": False},
                        ],
                        "explanation": "Option 1 accurately reflects the foundational relationship.",
                    },
                    {
                        "question_type": "true_false",
                        "prompt": "Assessment evidence is required before claiming topic mastery.",
                        "points": 5.0,
                        "options": [
                            {"text": "True", "is_correct": True},
                            {"text": "False", "is_correct": False},
                        ],
                        "explanation": "Mastery is derived from actual assessment performance.",
                    },
                    {
                        "question_type": "short_answer",
                        "prompt": "Briefly explain one practical application of this topic.",
                        "points": 5.0,
                        "reference_answer": "A clear explanation linking the concept to a concrete example.",
                        "rubric_criteria": [
                            {"name": "clarity", "description": "Clear and structured explanation", "max_points": 2.5},
                            {"name": "accuracy", "description": "Conceptually accurate application", "max_points": 2.5},
                        ],
                    },
                ],
            }
        )

    if name == "SubjectiveEvaluationOutput":
        return schema.model_validate(
            {
                "points_awarded": 4.0,
                "is_correct": True,
                "comment": "Clear explanation addressing the key concept; minor detail could be expanded.",
                "strengths": ["Addresses core principle"],
                "improvements": ["Include a concrete numerical example"],
            }
        )

    if name == "TutorLLMOutput":
        return schema.model_validate(
            {
                "answer": "Based on the course material [1], the concept builds directly on the core definition provided in the text.",
                "clarifying_question": "Would you like to walk through a practice example on this topic?",
                "confidence": "high",
            }
        )

    if name == "ModuleSummaryLLMOutput":
        return schema.model_validate(
            {
                "summary": (
                    "This module introduces core foundational concepts and explains how they connect to practical problem solving. "
                    "Learners review key definitions, structured examples, and essential evaluation techniques."
                ),
                "sufficient_context": True,
            }
        )

    if name == "ElaborationPayload":
        return schema.model_validate({"elaborations": {}})

    # Generic fallback for any Pydantic model
    kwargs: dict[str, Any] = {}
    for fname, finfo in schema.model_fields.items():
        if not finfo.is_required():
            continue
        ann = finfo.annotation
        origin = get_origin(ann)
        if ann is str:
            kwargs[fname] = f"mock_{fname}"
        elif ann is int:
            kwargs[fname] = 1
        elif ann is float:
            kwargs[fname] = 1.0
        elif ann is bool:
            kwargs[fname] = True
        elif origin is list:
            kwargs[fname] = []
        elif origin is dict:
            kwargs[fname] = {}
        elif isinstance(ann, type) and issubclass(ann, BaseModel):
            kwargs[fname] = _build_mock_model(ann, prompt_text)
        else:
            kwargs[fname] = None
    return schema.model_validate(kwargs)


class MockInferenceGateway:
    """Deterministic mock gateway for tests and offline development."""

    def __init__(self, *, model_name: str = "mock-gpt-4.1-mini", embedding_model: str = "text-embedding-3-small", embedding_dim: int = 1536) -> None:
        self.model_name = model_name
        self.embedding_model = embedding_model
        self.embedding_dim = embedding_dim

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        output = f"[MOCK RESPONSE] {last_user[:160]}".strip()
        prompt_tokens = sum(max(1, len(m.content) // 4) for m in messages)
        return GenerationResult(
            output=output,
            model=model or self.model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=max(1, len(output) // 4),
            request_id=f"mock-{uuid.uuid4().hex[:12]}",
        )

    async def agenerate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        return self.generate(messages, model=model, temperature=temperature, timeout_s=timeout_s)

    def generate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]:
        prompt_text = "\n".join(m.content for m in messages)
        obj = _build_mock_model(schema, prompt_text)
        prompt_tokens = sum(max(1, len(m.content) // 4) for m in messages)
        return StructuredResult(
            output=obj,
            model=model or self.model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=40,
            request_id=f"mock-{uuid.uuid4().hex[:12]}",
        )

    async def agenerate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]:
        return self.generate_structured(messages, schema, model=model, temperature=temperature, timeout_s=timeout_s)

    def generate_with_tools(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        tool_executor: Callable[[str, dict[str, Any]], str],
        model: str | None = None,
        max_rounds: int = 4,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        return self.generate(messages, model=model, timeout_s=timeout_s)

    def embed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult:
        vectors = [_deterministic_embedding(t, self.embedding_dim) for t in texts]
        prompt_tokens = sum(max(1, len(t) // 4) for t in texts)
        return EmbeddingResult(
            vectors=vectors,
            model=model or self.embedding_model,
            prompt_tokens=prompt_tokens,
            request_id=f"mock-{uuid.uuid4().hex[:12]}",
        )

    async def aembed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult:
        return self.embed(texts, model=model, timeout_s=timeout_s)
