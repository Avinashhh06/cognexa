"""Workflow 4: Assessment Evaluation LangGraph workflow (deterministic objective + AI subjective)."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.assessment_evaluator import AssessmentEvaluatorAgent
from app.services.inference.gateway import InferenceGateway


class QuestionItem(TypedDict):
    question_id: str
    question_type: str
    prompt: str
    points: float
    correct_option_ids: list[str]
    selected_option_ids: list[str]
    answer_text: str | None
    reference_answer: str | None
    rubric_criteria: dict[str, Any] | None


class GradedItem(TypedDict):
    question_id: str
    points_awarded: float
    is_correct: bool | None
    comment: str


class EvaluationWorkflowState(TypedDict, total=False):
    submission_id: str
    items: list[QuestionItem]
    graded_items: list[GradedItem]
    total_score: float
    max_score: float
    evaluator: str
    usage: dict[str, Any]
    status: str


def build_assessment_evaluation_workflow(gateway: InferenceGateway):
    evaluator_agent = AssessmentEvaluatorAgent(gateway)

    def auto_grade_objective(state: EvaluationWorkflowState) -> EvaluationWorkflowState:
        graded: list[GradedItem] = []
        for item in state.get("items", []):
            qtype = item["question_type"]
            if qtype in ("mcq", "true_false", "multi_select"):
                expected = set(item.get("correct_option_ids") or [])
                selected = set(item.get("selected_option_ids") or [])
                if qtype in ("mcq", "true_false"):
                    ok = bool(expected) and selected == expected
                    pts = float(item["points"]) if ok else 0.0
                else:
                    if not expected:
                        ok, pts = False, 0.0
                    else:
                        ok = selected == expected
                        # Partial credit for multi_select without penalty below 0
                        hits = len(selected & expected)
                        false_pos = len(selected - expected)
                        ratio = max(0.0, (hits - false_pos) / len(expected))
                        pts = round(float(item["points"]) * ratio, 2)
                graded.append(
                    {
                        "question_id": item["question_id"],
                        "points_awarded": pts,
                        "is_correct": ok,
                        "comment": "Correct." if ok else "Incorrect selection.",
                    }
                )
        return {"graded_items": graded}

    async def evaluate_subjective(state: EvaluationWorkflowState) -> EvaluationWorkflowState:
        graded = list(state.get("graded_items") or [])
        used_ai = False
        total_prompt = 0
        total_completion = 0
        model_name = "deterministic"

        for item in state.get("items", []):
            if item["question_type"] in ("short_answer", "essay"):
                used_ai = True
                res, usage = await evaluator_agent.evaluate_subjective(
                    question_prompt=item["prompt"],
                    student_answer=item.get("answer_text") or "",
                    max_points=float(item["points"]),
                    reference_answer=item.get("reference_answer"),
                    rubric_criteria=item.get("rubric_criteria"),
                )
                model_name = usage.get("model", model_name)
                total_prompt += int(usage.get("prompt_tokens", 0))
                total_completion += int(usage.get("completion_tokens", 0))
                graded.append(
                    {
                        "question_id": item["question_id"],
                        "points_awarded": res.points_awarded,
                        "is_correct": res.is_correct,
                        "comment": res.comment,
                    }
                )

        total_score = round(sum(g["points_awarded"] for g in graded), 2)
        max_score = round(sum(float(i["points"]) for i in state.get("items", [])), 2)
        return {
            "graded_items": graded,
            "total_score": total_score,
            "max_score": max_score,
            "evaluator": "agent" if used_ai else "auto",
            "usage": {"model": model_name, "prompt_tokens": total_prompt, "completion_tokens": total_completion},
            "status": "evaluated",
        }

    g = StateGraph(EvaluationWorkflowState)
    g.add_node("auto_grade_objective", auto_grade_objective)
    g.add_node("evaluate_subjective", evaluate_subjective)
    g.add_edge(START, "auto_grade_objective")
    g.add_edge("auto_grade_objective", "evaluate_subjective")
    g.add_edge("evaluate_subjective", END)
    return g.compile()


async def run_assessment_evaluation(
    *,
    submission_id: str,
    items: list[QuestionItem],
    gateway: InferenceGateway,
) -> EvaluationWorkflowState:
    graph = build_assessment_evaluation_workflow(gateway)
    return await graph.ainvoke({"submission_id": submission_id, "items": items}, config={"recursion_limit": 15})
