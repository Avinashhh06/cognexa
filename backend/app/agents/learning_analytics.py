"""Agent 6: Learning Analytics Agent — engagement, mastery, risk, and cohort analytics."""
from __future__ import annotations

from typing import Sequence

from pydantic import BaseModel

from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.reference import ReferenceCohort, load_reference_cohort
from app.adaptive_learning.schemas import (
    AdaptiveReport,
    LearnerSnapshot,
    MasteryEvidence,
)


class AnalyticsSummary(BaseModel):
    learner_id: str
    origin: str
    engagement_level: str
    engagement_pattern: str
    composite_percentile: float | None
    risk_level: str
    risk_score: float
    recommended_difficulty: str
    scaffolding: str
    topics_tracked: int
    established_topics: int
    limitations: list[str]


class LearningAnalyticsAgent:
    """Computes deterministic engagement, risk, and mastery analytics without conflating engagement with mastery."""

    def __init__(self, cohort: ReferenceCohort | None = None) -> None:
        self._cohort = cohort or load_reference_cohort()

    def analyze(
        self,
        snapshot: LearnerSnapshot,
        evidence: Sequence[MasteryEvidence] = (),
        *,
        topic_id: str | None = None,
    ) -> AdaptiveReport:
        progress = track_progress(snapshot.learner_id, list(evidence))
        return build_report(snapshot, progress=progress, topic_id=topic_id, cohort=self._cohort)

    def summarize(
        self,
        snapshot: LearnerSnapshot,
        evidence: Sequence[MasteryEvidence] = (),
    ) -> AnalyticsSummary:
        report = self.analyze(snapshot, evidence)
        established = sum(1 for t in report.topic_progress if t.status == "established")
        return AnalyticsSummary(
            learner_id=report.learner_id,
            origin=report.origin,
            engagement_level=report.engagement.level,
            engagement_pattern=report.engagement.pattern,
            composite_percentile=report.engagement.composite_percentile,
            risk_level=report.risk.level,
            risk_score=report.risk.score,
            recommended_difficulty=report.difficulty.level,
            scaffolding=report.difficulty.scaffolding,
            topics_tracked=len(report.topic_progress),
            established_topics=established,
            limitations=report.limitations,
        )
