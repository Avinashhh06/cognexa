"""Study Planner Agent: AdaptiveReport -> WeeklyStudyPlan (deterministic, no LLM)."""
from __future__ import annotations

from app.adaptive_learning.planner import plan_week
from app.adaptive_learning.schemas import AdaptiveReport, WeeklyStudyPlan


class StudyPlannerAgent:
    def run(self, report: AdaptiveReport, topics: list[str] | None = None, available_days: list[str] | None = None) -> WeeklyStudyPlan:
        return plan_week(report, topics, available_days)
