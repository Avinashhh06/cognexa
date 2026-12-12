import pytest
from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.planner import plan_week
from app.agents.study_planner import StudyPlannerAgent
from .fixtures import AT_RISK, STRONG, ev, snap

DAYS5 = ["Mon", "Wed", "Fri", "Sat", "Sun"]


def kinds(p): return [(a.kind, a.topic_id) for s in p.sessions for a in s.activities]


def test_unknown_pace_gives_empty_plan():
    r = build_report(snap(raised_hands=None, visited_resources=None, announcements_viewed=None, discussion_participation=None, absence_band=None))
    p = plan_week(r)
    assert p.sessions == [] and p.total_minutes == 0 and p.assumptions


def test_supported_plan_shape_and_no_invented_days():
    p = plan_week(build_report(snap(**AT_RISK)), ["algebra", "geometry"])
    assert p.pace == "supported" and len(p.sessions) <= 4 and all(s.day is None and s.minutes == 25 for s in p.sessions)
    assert any("unscheduled" in a for a in p.assumptions)
    assert ("diagnostic", "algebra") in kinds(p) and ("diagnostic", "geometry") in kinds(p)


def test_days_used_and_sorted_and_reduced():
    r = build_report(snap(**AT_RISK))
    p = plan_week(r, ["a"], ["Fri", "Mon"])
    assert len(p.sessions) <= 2 and [s.day for s in p.sessions] == sorted([s.day for s in p.sessions], key=["Mon", "Fri"].index)
    assert any("reduced" in a for a in p.assumptions)
    assert {s.day for s in plan_week(r, ["a"], DAYS5).sessions} <= set(DAYS5)


def test_invalid_day_rejected():
    with pytest.raises(ValueError):
        plan_week(build_report(snap(**AT_RISK)), None, ["Funday"])


def test_gap_review_targets_weakest_assessed_topic():
    prog = track_progress("demo-a", ev("demo-a", "algebra", [0.3, 0.35, 0.4]) + ev("demo-a", "geometry", [0.9, 0.9, 0.9]))
    p = plan_week(build_report(snap(), progress=prog), ["algebra", "geometry"])
    assert ("targeted_practice", "algebra") in kinds(p) and ("targeted_practice", "geometry") not in kinds(p)
    assert not any(k == "diagnostic" for k, _ in kinds(p))


def test_extension_targets_strongest_topic_when_accelerated():
    prog = track_progress("demo-a", ev("demo-a", "algebra", [0.9] * 5) + ev("demo-a", "geometry", [0.95] * 5))
    r = build_report(snap(**STRONG), progress=prog)
    p = plan_week(r, ["algebra", "geometry"])
    assert p.pace == "accelerated" and all(s.minutes == 45 for s in p.sessions) and ("extension_task", "geometry") in kinds(p)


def test_activity_text_comes_from_rules_not_planner():
    r = build_report(snap(**AT_RISK)); p = plan_week(r)
    actions = {x.code: x.action for x in r.recommendations}
    assert all(a.description == actions[a.source_code] for s in p.sessions for a in s.activities)


def test_cap_per_session_and_total_minutes():
    p = plan_week(build_report(snap(**AT_RISK)), ["a", "b", "c", "d"])
    assert all(len(s.activities) <= 3 for s in p.sessions) and p.total_minutes == sum(s.minutes for s in p.sessions)


def test_deterministic_and_agent_wrapper():
    r = build_report(snap(**AT_RISK))
    assert plan_week(r, ["a"], DAYS5).model_dump() == StudyPlannerAgent().run(r, ["a"], DAYS5).model_dump()


def test_no_topics_note():
    assert any("not topic-specific" in a for a in plan_week(build_report(snap(**AT_RISK))).assumptions)


def test_mid_mastery_topic_gets_routine_review_without_targeted_practice_or_duplication():
    from app.adaptive_learning.schemas import Recommendation

    prog = track_progress("demo-a", ev("demo-a", "dl-intro", [0.65, 0.875, 0.7625]))
    report = build_report(snap(**STRONG), progress=prog)
    report.recommendations = [
        Recommendation(code="GAP_REVIEW", priority=1, title="Review", action="Practice weak topic.", rationale="test", evidence=[]),
        Recommendation(code="STEADY_PROGRESS", priority=2, title="Steady", action="Reinforce developing topic.", rationale="test", evidence=[]),
        Recommendation(code="DIAGNOSTIC_FIRST", priority=3, title="Diag", action="Run diagnostic.", rationale="test", evidence=[]),
    ]
    p = plan_week(report, ["dl-intro", "activation-fn"], available_days=["Mon", "Wed", "Fri"], weekly_minutes_budget=360)
    act_pairs = kinds(p)
    assert ("routine_review", "dl-intro") in act_pairs
    assert ("targeted_practice", "dl-intro") not in act_pairs
    assert ("extension_task", "dl-intro") not in act_pairs
    assert ("diagnostic", "activation-fn") in act_pairs
    scheduled_ids = [tid for _, tid in act_pairs if tid is not None]
    assert len(scheduled_ids) == len(set(scheduled_ids))


def test_mastery_thresholds_route_weak_mid_strong_without_fallback_duplication():
    from app.adaptive_learning.schemas import Recommendation

    prog = (
        track_progress("demo-a", ev("demo-a", "weak-t", [0.3, 0.35, 0.4]))
        + track_progress("demo-a", ev("demo-a", "mid-t", [0.7625, 0.7625, 0.7625]))
        + track_progress("demo-a", ev("demo-a", "strong-t", [0.9, 0.92, 0.95]))
    )
    report = build_report(snap(**STRONG), progress=prog)
    p = plan_week(report, ["weak-t", "mid-t", "strong-t"], available_days=["Mon", "Wed", "Fri"], weekly_minutes_budget=360)
    act_pairs = kinds(p)
    assert ("targeted_practice", "weak-t") in act_pairs
    assert ("routine_review", "mid-t") in act_pairs
    assert ("extension_task", "strong-t") in act_pairs
    scheduled_ids = [tid for _, tid in act_pairs if tid is not None]
    assert len(scheduled_ids) == len(set(scheduled_ids))

    # When no weak or strong topic exists, neither targeted_practice nor extension_task falls back to mid-mastery
    mid_only = track_progress("demo-a", ev("demo-a", "mid-only", [0.7625, 0.7625, 0.7625]))
    r_mid = build_report(snap(**STRONG), progress=mid_only)
    r_mid.recommendations = [
        Recommendation(code="GAP_REVIEW", priority=1, title="Review", action="Practice weak topic.", rationale="test", evidence=[]),
        Recommendation(code="CHALLENGE_EXTENSION", priority=2, title="Extend", action="Extend strong topic.", rationale="test", evidence=[]),
        Recommendation(code="STEADY_PROGRESS", priority=3, title="Steady", action="Reinforce developing topic.", rationale="test", evidence=[]),
    ]
    p_mid = plan_week(r_mid, ["mid-only"], available_days=["Mon", "Wed", "Fri"], weekly_minutes_budget=180)
    assert kinds(p_mid) == [("routine_review", "mid-only")]
