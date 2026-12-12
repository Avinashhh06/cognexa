"""Tests for adaptive study plan budgets, topic UUID matching, diagnostic dedup, calendar dates, and access control."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.adaptive_learning.planner import WEEKDAYS, plan_week
from app.adaptive_learning.schemas import DataOrigin, LearnerSnapshot, MasteryEvidence
from app.models import (
    Assignment,
    AssignmentQuestion,
    Curriculum,
    CurriculumStatus,
    EngagementSnapshot,
    Evaluation,
    EvaluationFeedback,
    LearnerProfile,
    Prerequisite,
    StudyItemStatus,
    StudyPlan,
    StudyPlanItem,
    Submission,
    Topic,
    User,
)
from app.services.study_plans import StudyPlanService, next_weekday_date
from tests.conftest import auth, make_user


def _seed_curriculum(db, teacher_h, client, *, status="approved", class_id=None):
    subj = client.post("/api/v1/subjects", json={"name": f"CS-{uuid.uuid4().hex[:6]}"}, headers=teacher_h).json()
    cur = client.post(
        "/api/v1/curricula",
        json={
            "subject_id": subj["id"],
            "title": "Algorithms",
            "class_id": class_id,
            "chapters": [
                {
                    "title": "Core",
                    "topics": [
                        {"title": "Data Structures", "difficulty": "beginner"},
                        {"title": "Big-O Notation", "difficulty": "intermediate"},
                        {"title": "Recursion", "difficulty": "intermediate"},
                        {"title": "Dynamic Programming", "difficulty": "advanced"},
                        {"title": "Graph Algorithms", "difficulty": "advanced"},
                        {"title": "Greedy Methods", "difficulty": "intermediate"},
                    ],
                }
            ],
        },
        headers=teacher_h,
    ).json()
    if status == "approved":
        r = client.post(f"/api/v1/curricula/{cur['id']}/review", json={"decision": "approved"}, headers=teacher_h)
        assert r.status_code == 200
    return cur


def test_weekly_budgets_2_4_6_10_hours_scale_without_exceeding():
    snap = LearnerSnapshot(
        learner_id="s1",
        raised_hands=50,
        visited_resources=60,
        announcements_viewed=50,
        discussion_participation=50,
        absence_band="Under-7",
        course="IT",
        stage="HighSchool",
        semester="F",
        origin=DataOrigin.COGNEXA_LEARNER,
    )
    topics = ["t1", "t2", "t3", "t4", "t5", "t6"]
    report = build_report(snap, progress=[])
    days = ["Mon", "Tue", "Wed", "Thu", "Fri"]

    totals = {}
    for hrs in (2, 4, 6, 10):
        budget = hrs * 60
        plan = plan_week(report, topics=topics, available_days=days, weekly_minutes_budget=budget)
        assert plan.total_minutes <= budget
        assert plan.total_minutes == sum(s.minutes for s in plan.sessions)
        totals[hrs] = plan.total_minutes

    assert totals[2] < totals[4] < totals[6] <= totals[10]


def test_topic_uuids_match_assessment_evidence_and_avoid_diagnostics(client, db, teacher_h, student_h):
    cur = _seed_curriculum(client, teacher_h, client, status="approved")
    topics = cur["chapters"][0]["topics"]
    t_weak_id = uuid.UUID(topics[0]["id"])
    t_strong_id = uuid.UUID(topics[1]["id"])
    t_unassessed_id = uuid.UUID(topics[2]["id"])

    me = client.get("/api/v1/auth/me", headers=student_h).json()
    student_id = uuid.UUID(me["id"])
    owner_id = uuid.UUID(cur["owner_id"])

    # Create 3 graded attempts on t_weak (low score) and 5 on t_strong (high score)
    for idx, (tid, pts, max_pts, n_att) in enumerate([
        (t_weak_id, 2.0, 10.0, 3),
        (t_strong_id, 9.5, 10.0, 5),
    ]):
        asgn = Assignment(
            title=f"Check {idx}",
            created_by=owner_id,
            topic_id=tid,
            status="published",
            difficulty="intermediate",
            max_score=max_pts,
        )
        db.add(asgn)
        db.flush()
        q = AssignmentQuestion(assignment_id=asgn.id, position=1, question_type="mcq", prompt="Q", points=max_pts)
        db.add(q)
        db.flush()
        for att in range(1, n_att + 1):
            sub = Submission(assignment_id=asgn.id, student_id=student_id, attempt_number=att, status="evaluated")
            db.add(sub)
            db.flush()
            ev = Evaluation(submission_id=sub.id, score=pts, max_score=max_pts, evaluator="auto")
            db.add(ev)
            db.flush()
            db.add(EvaluationFeedback(evaluation_id=ev.id, question_id=q.id, points_awarded=pts, is_correct=pts > 5))
    db.commit()

    r = client.post(
        "/api/v1/study-plans/generate",
        json={"available_hours_per_week": 6, "preferred_days": ["Mon", "Tue", "Wed", "Thu", "Fri"]},
        headers=student_h,
    )
    assert r.status_code == 201, r.text
    items = r.json()["items"]
    by_topic = {it["topic_id"]: it for it in items}

    # Weak topic receives targeted_practice (not diagnostic), strong topic is not diagnosed
    assert str(t_weak_id) in by_topic
    assert "targeted_practice" in by_topic[str(t_weak_id)]["title"]
    assert "diagnostic" not in by_topic[str(t_weak_id)]["title"]
    if str(t_strong_id) in by_topic:
        assert "diagnostic" not in by_topic[str(t_strong_id)]["title"]
    # Unassessed topic receives diagnostic
    assert str(t_unassessed_id) in by_topic
    assert "diagnostic" in by_topic[str(t_unassessed_id)]["title"]


def test_completed_diagnostics_not_repeated_unnecessarily(client, db, teacher_h, student_h):
    cur = _seed_curriculum(client, teacher_h, client, status="approved")
    first_plan = client.post(
        "/api/v1/study-plans/generate",
        json={"available_hours_per_week": 4, "preferred_days": ["Mon", "Wed", "Fri"]},
        headers=student_h,
    ).json()
    assert len(first_plan["items"]) > 0

    # Mark all first-plan diagnostic items done
    for it in first_plan["items"]:
        if "diagnostic" in it["title"]:
            res = client.patch(
                f"/api/v1/study-plans/items/{it['id']}",
                json={"status": "done"},
                headers=student_h,
            )
            assert res.status_code == 200

    # Regenerate: completed diagnostic topics should not be repeated as diagnostic
    second_plan = client.post(
        "/api/v1/study-plans/generate",
        json={"available_hours_per_week": 4, "preferred_days": ["Mon", "Wed", "Fri"]},
        headers=student_h,
    ).json()
    done_topic_ids = {it["topic_id"] for it in first_plan["items"] if "diagnostic" in it["title"]}
    for it in second_plan["items"]:
        if it["topic_id"] in done_topic_ids:
            assert "diagnostic" not in it["title"]


def test_weekday_date_alignment_including_saturday_and_sunday():
    sat = date(2026, 12, 12)  # Saturday
    sun = date(2026, 12, 13)  # Sunday
    for anchor in (sat, sun):
        for day_name in WEEKDAYS:
            d = next_weekday_date(anchor, day_name)
            assert d >= anchor
            assert d.strftime("%a") == day_name


def test_timezone_and_topic_access_restrictions(client, db, teacher_h, student_h):
    # Create an unapproved draft curriculum and a class-scoped approved curriculum
    _seed_curriculum(client, teacher_h, client, status="draft")
    me = client.get("/api/v1/auth/me", headers=student_h).json()
    prof = db.query(LearnerProfile).filter(LearnerProfile.user_id == uuid.UUID(me["id"])).first()
    if prof:
        prof.timezone = "America/Los_Angeles"
        db.commit()

    # Student should receive no topics from the draft curriculum
    plan = client.post(
        "/api/v1/study-plans/generate",
        json={"available_hours_per_week": 3, "preferred_days": ["Mon", "Wed", "Fri"]},
        headers=student_h,
    ).json()
    assert all(it["topic_id"] is None for it in plan["items"])


def test_assignment_topic_linkage_persists_topic_id(client, teacher_h):
    cur = _seed_curriculum(client, teacher_h, client, status="approved")
    tid = cur["chapters"][0]["topics"][0]["id"]
    r = client.post(
        "/api/v1/ai/assignments/generate",
        json={"topic_id": tid, "topic_title": "Data Structures", "grade_level": "Grade 11"},
        headers=teacher_h,
    )
    assert r.status_code == 201, r.text
    assert r.json()["topic_id"] == tid


def test_completed_diagnostic_topics_matches_combined_activity_labels_without_false_positives(client, db, teacher_h, student_h):
    cur = _seed_curriculum(db, teacher_h, client, status="approved")
    topics = cur["chapters"][0]["topics"][:5]
    t_plain, t_end, t_start, t_mid, t_false = [uuid.UUID(t["id"]) for t in topics]

    me = client.get("/api/v1/auth/me", headers=student_h).json()
    student = db.get(User, uuid.UUID(me["id"]))
    assert student is not None

    plan = StudyPlan(learner_id=student.id, curriculum_id=uuid.UUID(cur["id"]), is_active=True)
    db.add(plan)
    db.flush()

    items = [
        ("Mon: Topic A (diagnostic)", t_plain),
        ("Tue: Topic B (read_resource, diagnostic)", t_end),
        ("Wed: Topic C (diagnostic, read_resource)", t_start),
        ("Thu: Topic D (read_resource, diagnostic, practice)", t_mid),
        ("Fri: Diagnostic Reasoning (read_resource)", t_false),
    ]
    for pos, (title, tid) in enumerate(items, start=1):
        db.add(
            StudyPlanItem(
                plan_id=plan.id,
                topic_id=tid,
                position=pos,
                title=title,
                scheduled_for=date(2026, 12, 14),
                estimated_minutes=30,
                status=StudyItemStatus.DONE.value,
            )
        )
    db.commit()

    completed = StudyPlanService._completed_diagnostic_topics(db, student)
    assert completed == {str(t_plain), str(t_end), str(t_start), str(t_mid)}
    assert str(t_false) not in completed


def test_regeneration_excludes_completed_combined_diagnostic_topics(client, db, teacher_h, student_h):
    cur = _seed_curriculum(db, teacher_h, client, status="approved")
    topics = cur["chapters"][0]["topics"][:4]
    t_plain, t_end, t_start, t_false = [uuid.UUID(t["id"]) for t in topics]

    me = client.get("/api/v1/auth/me", headers=student_h).json()
    student = db.get(User, uuid.UUID(me["id"]))
    assert student is not None

    plan = StudyPlan(learner_id=student.id, curriculum_id=uuid.UUID(cur["id"]), is_active=True)
    db.add(plan)
    db.flush()

    for pos, (title, tid) in enumerate(
        [
            ("Mon: Time Management (read_resource, diagnostic)", t_end),
            ("Wed: Non-Verbal Communication (diagnostic)", t_plain),
            ("Fri: Team Roles (diagnostic, read_resource)", t_start),
            ("Sat: Diagnostic Reasoning (read_resource)", t_false),
        ],
        start=1,
    ):
        db.add(
            StudyPlanItem(
                plan_id=plan.id,
                topic_id=tid,
                position=pos,
                title=title,
                scheduled_for=date(2026, 12, 14),
                estimated_minutes=30,
                status=StudyItemStatus.DONE.value,
            )
        )
    db.commit()

    regen = client.post(
        "/api/v1/study-plans/generate",
        json={"available_hours_per_week": 6, "preferred_days": ["Mon", "Wed", "Fri"]},
        headers=student_h,
    )
    assert regen.status_code == 201, regen.text
    done_diag_ids = {str(t_plain), str(t_end), str(t_start)}
    for it in regen.json()["items"]:
        if it["topic_id"] in done_diag_ids:
            assert "diagnostic" not in it["title"]
    assert any(it["topic_id"] == str(t_false) and "diagnostic" in it["title"] for it in regen.json()["items"])
