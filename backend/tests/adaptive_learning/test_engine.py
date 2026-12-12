import pytest
from pydantic import ValidationError
from app.adaptive_learning import engine as e
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.schemas import LearnerSnapshot
from .fixtures import AT_RISK, PASSIVE, STRONG, ev, snap


def codes(r): return [x.code for x in r.recommendations]


def test_at_risk_learner():
    r = e.build_report(snap(**AT_RISK))
    assert r.risk.level == "high" and r.pace.pace == "supported" and r.difficulty.scaffolding == "high"
    assert {"ATTENDANCE_RECOVERY", "RESOURCE_ACTIVATION", "DIAGNOSTIC_FIRST"} <= set(codes(r))
    assert all(x.evidence for x in r.recommendations)


def test_strong_learner_without_evidence_not_accelerated():
    r = e.build_report(snap(**STRONG))
    assert r.risk.level == "low" and r.pace.pace == "standard"
    assert r.difficulty.basis == "default_pending_diagnostic" and r.difficulty.level == "core"
    assert any("withheld" in x for x in r.pace.rationale)
    assert "CHALLENGE_EXTENSION" not in codes(r)


def test_strong_learner_with_evidence_accelerates_and_extends():
    prog = track_progress("demo-a", ev("demo-a", "t1", [0.9, 0.92, 0.95, 0.9, 0.93]))
    r = e.build_report(snap(**STRONG), progress=prog)
    assert r.pace.pace == "accelerated" and r.difficulty.level == "extension" and "CHALLENGE_EXTENSION" in codes(r)


def test_weak_topic_evidence_drives_foundational_and_gap_review():
    prog = track_progress("demo-a", ev("demo-a", "t1", [0.3, 0.4, 0.35]))
    r = e.build_report(snap(), progress=prog)
    assert r.difficulty.level == "foundational" and "GAP_REVIEW" in codes(r)
    assert "DIAGNOSTIC_FIRST" not in codes(r)


def test_engagement_alone_never_sets_difficulty_basis():
    for kw in (AT_RISK, STRONG, PASSIVE):
        assert e.build_report(snap(**kw)).difficulty.basis == "default_pending_diagnostic"


def test_passive_pattern():
    r = e.build_report(snap(**PASSIVE))
    assert r.engagement.pattern == "passive_consumer" and "ACTIVE_PARTICIPATION" in codes(r)


def test_missing_data_not_invented():
    s = snap(raised_hands=None, visited_resources=None, announcements_viewed=None, discussion_participation=None, absence_band=None)
    r = e.build_report(s)
    assert r.engagement.level == "unknown" and r.risk.level == "unknown" and r.risk.score is None and r.pace.pace == "unknown"
    assert not any(x.code in ("ATTENDANCE_RECOVERY", "RESOURCE_ACTIVATION") for x in r.recommendations)


def test_partial_data_normalises_score_and_notes():
    s = snap(announcements_viewed=None, discussion_participation=None, **{k: v for k, v in AT_RISK.items() if k in ("raised_hands", "visited_resources", "absence_band")})
    r = e.build_report(s)
    assert r.risk.level != "unknown" and r.engagement.complete is False and any("normalised" in n for n in r.risk.notes)


def test_deterministic():
    a, b = e.build_report(snap(**AT_RISK)), e.build_report(snap(**AT_RISK))
    assert a.model_dump() == b.model_dump()


def test_percentiles_monotonic_and_bounded():
    ref = e.load_reference()
    ps = [ref.percentile("raised_hands", v) for v in range(0, 101, 10)]
    assert ps == sorted(ps) and 0 <= ps[0] and ps[-1] <= 100


def test_limitations_always_present_and_mention_mastery():
    r = e.build_report(snap())
    assert any("mastery" in x.lower() for x in r.limitations)


def test_synthetic_rejected_in_production(monkeypatch):
    monkeypatch.setenv("COGNEXA_ENV", "production")
    with pytest.raises(e.SyntheticInProductionError):
        e.build_report(snap())


def test_invalid_inputs_rejected():
    for bad in (dict(raised_hands=101), dict(raised_hands=-1), dict(absence_band="7"), dict(semester="X"), dict(learner_id=""), dict(extra_field=1)):
        with pytest.raises(ValidationError):
            snap(**bad)


def test_risk_level_monotonic_in_absence():
    base = dict(AT_RISK); base["absence_band"] = "Under-7"
    assert e.build_report(snap(**base)).risk.score < e.build_report(snap(**AT_RISK)).risk.score


def test_rules_are_config_driven(monkeypatch):
    rules = [{"code": "X", "priority": 1, "when": [{"metric": "risk_level", "op": "eq", "value": "high"}], "title": "t", "action": "a", "rationale": "r"}]
    monkeypatch.setattr(e, "load_rules", lambda: rules)
    assert codes(e.build_report(snap(**AT_RISK))) == ["X"]
