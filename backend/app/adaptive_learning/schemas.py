"""Typed contracts for the adaptive learning engine (Pydantic v2).

Every output field carries a Provenance so observed data, deterministic derivations, model predictions,
LLM text and synthetic demo data can never be confused downstream.
"""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Provenance(StrEnum):
    OBSERVED = "observed"                  # raw learner data / assessment evidence
    DERIVED = "derived_deterministic"      # computed by rules from observed data
    MODEL_PREDICTION = "model_prediction"  # ML estimate (xAPI band model)
    LLM_GENERATED = "llm_generated"        # free text from the LLM gateway
    SYNTHETIC_DEMO = "synthetic_demo"      # fabricated persona for tests/demos ONLY
    REFERENCE_DATASET = "reference_dataset"  # row from the public xAPI-Edu-Data benchmark (not a COGNEXA user)


class DataOrigin(StrEnum):
    COGNEXA_LEARNER = "cognexa_learner"
    REFERENCE_DATASET = "reference_dataset"
    SYNTHETIC_DEMO = "synthetic_demo"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=False)


class LearnerSnapshot(_Strict):
    """Cross-sectional engagement snapshot. Fields mirror what the LMS-style xAPI tracker records.

    All engagement counters are 0-100 as in the source dataset; COGNEXA's LMS adapter (Account 1) must
    normalise its own event counts to the SAME definition before calling the engine (see ID3_HANDOFF).
    Optional because a new learner has none: the engine never invents missing values.
    """
    learner_id: str = Field(min_length=1, max_length=64)
    origin: DataOrigin
    course: str | None = None
    stage: str | None = None
    semester: Literal["F", "S"] | None = None
    raised_hands: int | None = Field(default=None, ge=0, le=100)
    visited_resources: int | None = Field(default=None, ge=0, le=100)
    announcements_viewed: int | None = Field(default=None, ge=0, le=100)
    discussion_participation: int | None = Field(default=None, ge=0, le=100)
    absence_band: Literal["Under-7", "Above-7"] | None = None
    observed_at: datetime | None = None

    @property
    def engagement_complete(self) -> bool:
        return None not in (self.raised_hands, self.visited_resources, self.announcements_viewed, self.discussion_participation)


class IndicatorProfile(_Strict):
    name: str
    value: int
    percentile: float = Field(ge=0, le=100, description="mid-rank percentile within the reference cohort")
    provenance: Provenance = Provenance.DERIVED


class EngagementProfile(_Strict):
    complete: bool
    indicators: list[IndicatorProfile] = []
    composite_percentile: float | None = Field(default=None, ge=0, le=100)
    level: Literal["low", "moderate", "high", "unknown"] = "unknown"
    pattern: Literal["balanced", "passive_consumer", "communication_gap", "low_all", "unknown"] = "unknown"
    reference_cohort: str = "xapi-edu-data-v1"
    provenance: Provenance = Provenance.DERIVED


class RiskFlag(_Strict):
    code: str
    weight: float
    evidence: str
    provenance: Provenance = Provenance.DERIVED


class ModelEstimate(_Strict):
    """Output of the xAPI band model. NOT topic mastery and NOT a grade."""
    band_probabilities: dict[Literal["L", "M", "H"], float]
    most_likely_band: Literal["L", "M", "H"]
    model_name: str
    caveat: str = ("Estimates the overall performance band (L/M/H) a cohort learner with this engagement pattern "
                   "typically had. Not a prediction of individual outcomes and not topic-level mastery.")
    provenance: Provenance = Provenance.MODEL_PREDICTION

    @model_validator(mode="after")
    def _sums_to_one(self):
        if abs(sum(self.band_probabilities.values()) - 1) > 1e-3:
            raise ValueError("probabilities must sum to 1")
        return self


class RiskAssessment(_Strict):
    level: Literal["low", "elevated", "high", "unknown"]
    score: float | None = Field(default=None, ge=0, le=1)
    flags: list[RiskFlag] = []
    model_estimate: ModelEstimate | None = None
    notes: list[str] = []
    provenance: Provenance = Provenance.DERIVED


class MasteryEvidence(_Strict):
    """One graded attempt collected through COGNEXA's own assessment workflow (Account 1 owns storage)."""
    learner_id: str
    topic_id: str
    score_fraction: float = Field(ge=0, le=1)
    max_points: float = Field(gt=0)
    assessed_at: datetime
    difficulty: Literal["foundational", "core", "extension"] | None = None
    origin: DataOrigin = DataOrigin.COGNEXA_LEARNER


class TopicProgress(_Strict):
    topic_id: str
    attempts: int
    mastery_estimate: float | None = Field(default=None, ge=0, le=1)
    status: Literal["no_evidence", "insufficient_evidence", "emerging", "developing", "established"]
    trend: Literal["improving", "stable", "declining", "unknown"] = "unknown"
    evidence_count_required: int
    provenance: Provenance = Provenance.DERIVED


class PacePlan(_Strict):
    pace: Literal["supported", "standard", "accelerated", "unknown"]
    content_volume_multiplier: float
    suggested_sessions_per_week: int | None = None
    rationale: list[str]
    provenance: Provenance = Provenance.DERIVED


class DifficultyPlan(_Strict):
    level: Literal["foundational", "core", "extension"]
    scaffolding: Literal["high", "medium", "low"]
    basis: Literal["topic_assessment_evidence", "default_pending_diagnostic"]
    rationale: list[str]
    provenance: Provenance = Provenance.DERIVED


class Recommendation(_Strict):
    code: str
    title: str
    action: str
    rationale: str
    evidence: list[str]
    priority: int
    provenance: Provenance = Provenance.DERIVED
    llm_elaboration: str | None = None  # LLM text, always separate from the rule-derived fields
    llm_provenance: Literal["llm_generated"] | None = None


class AdaptiveReport(_Strict):
    learner_id: str
    origin: DataOrigin
    engagement: EngagementProfile
    risk: RiskAssessment
    pace: PacePlan
    difficulty: DifficultyPlan
    recommendations: list[Recommendation]
    topic_progress: list[TopicProgress] = []
    limitations: list[str]
    policy_version: str


class PlannedActivity(_Strict):
    kind: Literal["diagnostic", "targeted_practice", "catch_up", "read_resource", "interactive_practice", "extension_task", "routine_review"]
    topic_id: str | None = None
    description: str  # copied from the rule-based recommendation action, not free-written
    source_code: str
    provenance: Provenance = Provenance.DERIVED


class StudySession(_Strict):
    index: int
    day: str | None = None  # only set when the caller supplied the learner's available days
    minutes: int
    activities: list[PlannedActivity]


class WeeklyStudyPlan(_Strict):
    learner_id: str
    origin: DataOrigin
    pace: Literal["supported", "standard", "accelerated", "unknown"]
    sessions: list[StudySession]
    total_minutes: int
    assumptions: list[str]
    policy_version: str
    provenance: Provenance = Provenance.DERIVED
