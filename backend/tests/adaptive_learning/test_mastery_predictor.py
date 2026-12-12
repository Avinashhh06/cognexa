from datetime import datetime
import pytest
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.predictor import predict_band
from app.adaptive_learning.schemas import DataOrigin, MasteryEvidence
from .fixtures import AT_RISK, STRONG, ev, snap


def test_no_evidence_empty():
    assert track_progress("l", []) == []


@pytest.mark.parametrize("n,status", [(1, "insufficient_evidence"), (2, "emerging"), (3, "developing"), (5, "established")])
def test_status_by_attempts(n, status):
    assert track_progress("l", ev("l", "t", [0.5] * n))[0].status == status


def test_trend():
    assert track_progress("l", ev("l", "t", [0.3, 0.5, 0.7, 0.9]))[0].trend == "improving"
    assert track_progress("l", ev("l", "t", [0.9, 0.7, 0.5, 0.3]))[0].trend == "declining"
    assert track_progress("l", ev("l", "t", [0.6, 0.6, 0.6, 0.6]))[0].trend == "stable"
    assert track_progress("l", ev("l", "t", [0.6, 0.9, 0.3]))[0].trend == "unknown"


def test_recency_weighting():
    p = track_progress("l", ev("l", "t", [0.2, 0.2, 0.9], step_days=30))[0]
    assert p.mastery_estimate > 0.55  # recent score dominates


def test_unordered_input_sorted():
    e = ev("l", "t", [0.2, 0.4, 0.6, 0.8]); e.reverse()
    assert track_progress("l", e)[0].trend == "improving"


def test_cross_learner_evidence_rejected():
    with pytest.raises(ValueError):
        track_progress("l", ev("other", "t", [0.5]))


def test_reference_rows_not_evidence():
    e = MasteryEvidence(learner_id="l", topic_id="t", score_fraction=.5, max_points=1, assessed_at=datetime(2026, 1, 1), origin=DataOrigin.REFERENCE_DATASET)
    with pytest.raises(ValueError):
        track_progress("l", [e])


def test_score_bounds():
    with pytest.raises(Exception):
        MasteryEvidence(learner_id="l", topic_id="t", score_fraction=1.2, max_points=1, assessed_at=datetime(2026, 1, 1))


def test_predict_incomplete_returns_none():
    assert predict_band(snap(raised_hands=None)) is None
    assert predict_band(snap(course=None)) is None


def test_predict_complete_valid_and_ordered():
    lo, hi = predict_band(snap(**AT_RISK)), predict_band(snap(**STRONG))
    assert abs(sum(lo.band_probabilities.values()) - 1) < 1e-3
    assert lo.band_probabilities["L"] > hi.band_probabilities["L"] and hi.band_probabilities["H"] > lo.band_probabilities["H"]
    assert "not topic-level mastery" in lo.caveat.lower() or "not topic" in lo.caveat.lower()
