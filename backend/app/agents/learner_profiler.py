"""Learner Profiler Agent: observed snapshot (+ optional assessment evidence) -> deterministic AdaptiveReport.

The model estimate is attached only when every model input was actually observed. No LLM here.
"""
from __future__ import annotations

from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.predictor import predict_band
from app.adaptive_learning.schemas import AdaptiveReport, LearnerSnapshot, MasteryEvidence


class LearnerProfilerAgent:
    def __init__(self, use_model: bool = True):
        self.use_model = use_model

    def run(self, snapshot: LearnerSnapshot, evidence: list[MasteryEvidence] | None = None, topic_id: str | None = None) -> AdaptiveReport:
        progress = track_progress(snapshot.learner_id, evidence or [])
        estimate = predict_band(snapshot) if self.use_model else None
        return build_report(snapshot, progress=progress, estimate=estimate, topic_id=topic_id)
