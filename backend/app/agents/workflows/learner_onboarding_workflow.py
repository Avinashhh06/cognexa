"""Workflow 1: Learner Onboarding LangGraph workflow."""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.adaptive_learning.engine import build_report
from app.adaptive_learning.planner import plan_week
from app.adaptive_learning.schemas import AdaptiveReport, DataOrigin, LearnerSnapshot, WeeklyStudyPlan
from app.agents.learner_profiler import LearnerProfilerAgent


class OnboardingState(TypedDict, total=False):
    learner_id: str
    grade_level: str
    preferred_difficulty: str
    weekly_study_minutes: int
    subject_interests: list[str]
    snapshot: LearnerSnapshot
    report: AdaptiveReport
    study_plan: WeeklyStudyPlan
    status: str
    warnings: list[str]


def build_learner_onboarding_workflow():
    profiler = LearnerProfilerAgent()

    def init_snapshot(state: OnboardingState) -> OnboardingState:
        snap = state.get("snapshot") or LearnerSnapshot(
            learner_id=state["learner_id"],
            raised_hands=0,
            visited_resources=0,
            announcements_viewed=0,
            discussion_participation=0,
            absence_band="Under-7",
            course=state.get("subject_interests", ["General"])[0] if state.get("subject_interests") else "General",
            stage=state.get("grade_level") or "MiddleSchool",
            semester="F",
            origin=DataOrigin.COGNEXA_LEARNER,
        )
        return {"snapshot": snap, "warnings": list(state.get("warnings") or [])}

    def profile_learner(state: OnboardingState) -> OnboardingState:
        report = profiler.run(state["snapshot"], [])
        return {"report": report}

    def create_starting_plan(state: OnboardingState) -> OnboardingState:
        topics = state.get("subject_interests") or ["Foundations"]
        plan = plan_week(
            state["report"],
            topics=topics,
            available_days=["Mon", "Wed", "Fri"],
        )
        return {"study_plan": plan, "status": "ok"}

    g = StateGraph(OnboardingState)
    g.add_node("init_snapshot", init_snapshot)
    g.add_node("profile_learner", profile_learner)
    g.add_node("create_starting_plan", create_starting_plan)
    g.add_edge(START, "init_snapshot")
    g.add_edge("init_snapshot", "profile_learner")
    g.add_edge("profile_learner", "create_starting_plan")
    g.add_edge("create_starting_plan", END)
    return g.compile()


async def run_learner_onboarding(
    *,
    learner_id: str,
    grade_level: str = "MiddleSchool",
    preferred_difficulty: str = "intermediate",
    weekly_study_minutes: int = 300,
    subject_interests: list[str] | None = None,
) -> OnboardingState:
    graph = build_learner_onboarding_workflow()
    return await graph.ainvoke(
        {
            "learner_id": learner_id,
            "grade_level": grade_level,
            "preferred_difficulty": preferred_difficulty,
            "weekly_study_minutes": weekly_study_minutes,
            "subject_interests": subject_interests or ["Core Foundations"],
        },
        config={"recursion_limit": 15},
    )
