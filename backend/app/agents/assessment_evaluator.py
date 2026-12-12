"""Agent 4: Assessment Evaluator Agent — evaluates subjective responses using rubrics."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.inference.gateway import InferenceGateway, Message


class SubjectiveEvaluationOutput(BaseModel):
    points_awarded: float = Field(ge=0.0)
    is_correct: bool
    comment: str = Field(min_length=1, max_length=1500)
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)


class AssessmentEvaluatorAgent:
    """Evaluates subjective (short_answer / essay) answers via centralized InferenceGateway."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def evaluate_subjective(
        self,
        *,
        question_prompt: str,
        student_answer: str,
        max_points: float,
        reference_answer: str | None = None,
        rubric_criteria: dict | None = None,
        timeout_s: float = 20.0,
    ) -> tuple[SubjectiveEvaluationOutput, dict]:
        if not student_answer.strip():
            return (
                SubjectiveEvaluationOutput(
                    points_awarded=0.0,
                    is_correct=False,
                    comment="No answer was provided.",
                    strengths=[],
                    improvements=["Provide a complete response addressing the prompt."],
                ),
                {"model": "deterministic", "prompt_tokens": 0, "completion_tokens": 0},
            )

        prompt = (
            "Evaluate the student's response fairly and constructively.\n"
            f"Question: {question_prompt}\n"
            f"Max Points: {max_points}\n"
            f"Reference Answer: {reference_answer or 'Not provided'}\n"
            f"Rubric Criteria: {rubric_criteria or {}}\n"
            f"Student Answer: {student_answer}\n"
            f"Award points between 0 and {max_points}."
        )
        res = await self._gateway.agenerate_structured(
            [
                Message(role="system", content="Grade strictly against the rubric and reference answer."),
                Message(role="user", content=prompt),
            ],
            SubjectiveEvaluationOutput,
            timeout_s=timeout_s,
        )
        clamped = min(max_points, max(0.0, float(res.output.points_awarded)))
        out = res.output.model_copy(update={"points_awarded": clamped})
        usage = {
            "model": res.model,
            "prompt_tokens": res.prompt_tokens,
            "completion_tokens": res.completion_tokens,
            "request_id": res.request_id,
        }
        return out, usage
