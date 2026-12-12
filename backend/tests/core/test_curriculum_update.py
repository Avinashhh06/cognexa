"""Tests for curriculum update endpoint, immutable versioning, authorization, and validation."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.models import Curriculum, CurriculumVersion
from tests.conftest import auth, make_user


def _create_subject_and_curriculum(client, teacher_h):
    s = client.post("/api/v1/subjects", json={"name": f"Physics-{uuid.uuid4().hex[:6]}"}, headers=teacher_h)
    assert s.status_code == 201, s.text
    sid = s.json()["id"]
    c = client.post(
        "/api/v1/curricula",
        json={
            "subject_id": sid,
            "title": "Initial AI Draft",
            "description": "Original AI description",
            "chapters": [
                {
                    "title": "Chapter 1",
                    "summary": "Intro summary",
                    "topics": [
                        {
                            "title": "Kinematics",
                            "description": "1D motion",
                            "estimated_minutes": 40,
                            "difficulty": "beginner",
                            "outcomes": ["Define velocity"],
                        }
                    ],
                }
            ],
        },
        headers=teacher_h,
    )
    assert c.status_code == 201, c.text
    return c.json()


def test_update_curriculum_creates_new_version_preserves_old_and_keeps_draft(client, db, teacher_h):
    created = _create_subject_and_curriculum(client, teacher_h)
    cid = created["id"]
    v1_id = created["current_version_id"]
    assert created["version_number"] == 1
    assert created["status"] == "draft"

    upd = client.put(
        f"/api/v1/curricula/{cid}",
        json={
            "title": "Teacher Edited Draft",
            "description": "Refined by teacher",
            "change_note": "Added chapter 2 and updated topic",
            "chapters": [
                {
                    "title": "Chapter 1 Edited",
                    "summary": "Updated summary",
                    "topics": [
                        {
                            "title": "Kinematics & Acceleration",
                            "description": "1D and 2D motion",
                            "estimated_minutes": 55,
                            "difficulty": "intermediate",
                            "outcomes": ["Compute velocity", "Compute acceleration"],
                        }
                    ],
                },
                {
                    "title": "Chapter 2: Dynamics",
                    "summary": "Forces",
                    "topics": [
                        {
                            "title": "Newton's Laws",
                            "estimated_minutes": 45,
                            "difficulty": "core" if False else "intermediate",
                            "outcomes": ["Apply F=ma"],
                        }
                    ],
                },
            ],
        },
        headers=teacher_h,
    )
    assert upd.status_code == 200, upd.text
    body = upd.json()
    assert body["title"] == "Teacher Edited Draft"
    assert body["description"] == "Refined by teacher"
    assert body["status"] == "draft"  # never auto-approved
    assert body["version_number"] == 2
    assert body["current_version_id"] != v1_id
    assert len(body["chapters"]) == 2
    assert body["chapters"][0]["topics"][0]["outcomes"] == ["Compute velocity", "Compute acceleration"]

    # Verify v1 is preserved in DB
    versions = list(
        db.scalars(
            select(CurriculumVersion)
            .where(CurriculumVersion.curriculum_id == uuid.UUID(cid))
            .order_by(CurriculumVersion.version_number)
        ).all()
    )
    assert len(versions) == 2
    assert versions[0].version_number == 1
    assert versions[0].chapters[0].title == "Chapter 1"
    assert versions[1].version_number == 2
    assert versions[1].change_note == "Added chapter 2 and updated topic"

    cur_row = db.get(Curriculum, uuid.UUID(cid))
    assert str(cur_row.current_version_id) == body["current_version_id"]


def test_update_curriculum_authorization_and_validation(client, db, teacher_h, student_h):
    created = _create_subject_and_curriculum(client, teacher_h)
    cid = created["id"]

    # Student cannot update
    r_student = client.put(
        f"/api/v1/curricula/{cid}",
        json={"title": "Hacked", "chapters": []},
        headers=student_h,
    )
    assert r_student.status_code == 403

    # Another teacher cannot update (draft is invisible -> 404)
    make_user(db, "other_teacher@example.com", "teacher", "Other Teacher")
    other_h = auth(client, "other_teacher@example.com")
    r_other = client.put(
        f"/api/v1/curricula/{cid}",
        json={"title": "Stolen", "chapters": []},
        headers=other_h,
    )
    assert r_other.status_code == 404

    # Invalid payload (empty title) -> 422
    r_bad = client.put(
        f"/api/v1/curricula/{cid}",
        json={"title": "", "chapters": []},
        headers=teacher_h,
    )
    assert r_bad.status_code == 422


def test_cors_allows_put_preflight(client):
    r = client.options(
        f"/api/v1/curricula/{uuid.uuid4()}",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert r.status_code == 200, r.text
    assert "PUT" in r.headers.get("access-control-allow-methods", "")
