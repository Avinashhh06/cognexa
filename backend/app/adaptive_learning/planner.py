"""Deterministic weekly study planner. Turns an AdaptiveReport into sessions; invents no times, topics or availability.

Inputs from the caller (Account 1 / curriculum): optional `topics` the learner is currently studying and optional
`available_days`. Without them the plan uses unnamed sessions and topic-less activities.
"""
from __future__ import annotations

from .engine import load_policy
from .schemas import AdaptiveReport, PlannedActivity, StudySession, WeeklyStudyPlan

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def plan_week(
    report: AdaptiveReport,
    topics: list[str] | None = None,
    available_days: list[str] | None = None,
    policy: dict | None = None,
    *,
    weekly_minutes_budget: int | None = None,
    completed_diagnostic_topics: set[str] | None = None,
) -> WeeklyStudyPlan:
    policy = policy or load_policy(); pl = policy["planner"]
    assumptions: list[str] = []
    pace = report.pace.pace
    n = report.pace.suggested_sessions_per_week
    if pace == "unknown" or n is None:
        return WeeklyStudyPlan(learner_id=report.learner_id, origin=report.origin, pace="unknown", sessions=[], total_minutes=0,
                               assumptions=["Not enough observed data to plan; collect engagement data or run a diagnostic first."],
                               policy_version=report.policy_version)
    if weekly_minutes_budget is not None and weekly_minutes_budget <= 0:
        return WeeklyStudyPlan(learner_id=report.learner_id, origin=report.origin, pace=pace, sessions=[], total_minutes=0,
                               assumptions=["Weekly minutes budget is 0; no sessions scheduled."],
                               policy_version=report.policy_version)

    # topics: weakest assessed first, then topics with no usable evidence (given order)
    prog = {p.topic_id: p for p in report.topic_progress if p.mastery_estimate is not None and p.status in ("developing", "established")}
    given = list(dict.fromkeys(topics or []))
    assessed = sorted([t for t in (given or list(prog)) if t in prog], key=lambda t: prog[t].mastery_estimate)
    unassessed = [t for t in given if t not in prog]
    done_diag = completed_diagnostic_topics or set()
    unassessed_for_diag = [t for t in unassessed if t not in done_diag]
    if not given and not prog:
        assumptions.append("No topics supplied or assessed: activities are not topic-specific.")
    if unassessed and not unassessed_for_diag:
        assumptions.append("Diagnostics already completed for unassessed topics; awaiting graded assessment results.")

    th = policy.get("mastery", {}).get("thresholds", {"foundational_below": 0.55, "extension_from": 0.85})
    weak_assessed = [t for t in assessed if (prog[t].mastery_estimate or 0.0) < th["foundational_below"]]
    mid_assessed = [t for t in assessed if th["foundational_below"] <= (prog[t].mastery_estimate or 0.0) < th["extension_from"]]
    strong_assessed = [t for t in reversed(assessed) if (prog[t].mastery_estimate or 0.0) >= th["extension_from"]]

    scoped = set(pl["topic_scoped_kinds"])
    queue: list[PlannedActivity] = []
    queued_topics: set[str] = set()
    for rec in sorted(report.recommendations, key=lambda r: (r.priority, r.code)):
        kind = pl["activity_for_code"].get(rec.code)
        if kind is None:
            continue
        if kind in scoped:
            if kind == "diagnostic":
                targets = unassessed_for_diag if unassessed_for_diag else ([] if unassessed else [None])
            elif kind == "targeted_practice":
                targets = weak_assessed if assessed else ([] if weekly_minutes_budget is not None else [None])
            elif kind == "extension_task":
                targets = strong_assessed if assessed else ([] if weekly_minutes_budget is not None else [None])
            elif kind == "routine_review":
                unscheduled_assessed = [t for t in assessed if t not in queued_topics]
                targets = (
                    mid_assessed
                    or unscheduled_assessed
                    or [t for t in unassessed if t in done_diag]
                    or ([] if (assessed or unassessed) else [None])
                )
            else:
                targets = (assessed + unassessed) or [None]
            if weekly_minutes_budget is None and kind not in ("diagnostic", "routine_review", "interactive_practice"):
                targets = targets[:1]
        else:
            targets = [None]
        for t in targets:
            if t is not None and t in queued_topics:
                continue
            queue.append(PlannedActivity(kind=kind, topic_id=t, description=rec.action, source_code=rec.code))
            if t is not None:
                queued_topics.add(t)

    # Ensure assessed topics with mid/high mastery and genuinely unassessed topics are represented when budget allows
    if weekly_minutes_budget is not None:
        queued_pairs = {(a.kind, a.topic_id) for a in queue}
        for t in weak_assessed:
            if ("targeted_practice", t) not in queued_pairs:
                queue.append(PlannedActivity(kind="targeted_practice", topic_id=t, description="Practice weak topic.", source_code="GAP_REVIEW"))
        for t in mid_assessed:
            if ("routine_review", t) not in queued_pairs:
                queue.append(PlannedActivity(kind="routine_review", topic_id=t, description="Reinforce developing topic.", source_code="STEADY_PROGRESS"))
        for t in strong_assessed:
            if ("extension_task", t) not in queued_pairs:
                queue.append(PlannedActivity(kind="extension_task", topic_id=t, description="Complete extension challenge.", source_code="CHALLENGE_EXTENSION"))
        for t in unassessed_for_diag:
            if ("diagnostic", t) not in queued_pairs:
                queue.append(PlannedActivity(kind="diagnostic", topic_id=t, description="Give a diagnostic assessment on this unassessed topic before choosing difficulty.", source_code="DIAGNOSTIC_FIRST"))

    if not queue:
        assumptions.append("No study activities derived from current recommendations.")

    min_m = pl.get("min_session_minutes", {}).get(pace, pl["session_minutes"][pace])
    max_m = pl.get("max_session_minutes", {}).get(pace, pl["session_minutes"][pace])
    per_act = pl.get("minutes_per_activity", 25)

    if weekly_minutes_budget is not None and available_days:
        bad = [d for d in available_days if d not in WEEKDAYS]
        if bad:
            raise ValueError(f"unknown weekdays {bad}")
        ordered = sorted(set(available_days), key=WEEKDAYS.index)
        max_by_budget = max(1, weekly_minutes_budget // min_m) if weekly_minutes_budget >= min_m else 1
        max_useful = max(1, len(queue)) if queue else 1
        n = min(len(ordered), max_by_budget, max(n, min(len(ordered), max_useful)))
        step = len(ordered) / n
        days = [ordered[int(i * step)] for i in range(n)]
    else:
        days = [None] * n
        if available_days:
            bad = [d for d in available_days if d not in WEEKDAYS]
            if bad:
                raise ValueError(f"unknown weekdays {bad}")
            ordered = sorted(set(available_days), key=WEEKDAYS.index)
            if len(ordered) < n:
                n = len(ordered); assumptions.append(f"Sessions reduced to {n} to fit the learner's available days.")
            step = len(ordered) / n
            days = [ordered[int(i * step)] for i in range(n)]
        else:
            assumptions.append("No availability supplied: sessions are unscheduled.")
    if n == 0:
        return WeeklyStudyPlan(learner_id=report.learner_id, origin=report.origin, pace=pace, sessions=[], total_minutes=0,
                               assumptions=assumptions + ["No available days supplied."], policy_version=report.policy_version)

    cap, mins = pl["max_activities_per_session"], pl["session_minutes"][pace]
    sessions = [StudySession(index=i + 1, day=days[i], minutes=mins, activities=[]) for i in range(n)]
    # highest-priority activities are spread across sessions in order; extra ones wrap, capped per session
    for j, act in enumerate(queue):
        placed = False
        for off in range(n):
            s = sessions[(j + off) % n]
            if len(s.activities) < cap:
                s.activities.append(act); placed = True; break
        if not placed:
            assumptions.append(f"Activity {act.source_code} dropped: weekly capacity reached.")
    sessions = [s for s in sessions if s.activities] or sessions

    if weekly_minutes_budget is not None:
        active_count = len(sessions)
        target_per_session = max(min_m, min(max_m, weekly_minutes_budget // active_count)) if active_count else mins
        remaining = weekly_minutes_budget
        for idx, s in enumerate(sessions):
            slots_left = active_count - idx
            has_topic_work = any(a.topic_id is not None for a in s.activities)
            desired = min(max_m, target_per_session) if has_topic_work else min_m
            max_for_this = remaining if slots_left == 1 else max(0, remaining - (slots_left - 1) * min(min_m, remaining // slots_left))
            alloc = min(desired, max_for_this)
            if alloc <= 0 and remaining > 0:
                alloc = min(remaining, desired)
            s.minutes = alloc
            remaining -= alloc
        sessions = [s for s in sessions if s.minutes > 0]

    return WeeklyStudyPlan(learner_id=report.learner_id, origin=report.origin, pace=pace, sessions=sessions,
                           total_minutes=sum(s.minutes for s in sessions), assumptions=assumptions, policy_version=report.policy_version)
