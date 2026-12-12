import pytest
from sqlalchemy import func, select

from app.database.session import get_db
from app.models import Role, Subject

TREE = {"title": "Algebra I", "chapters": [
    {"title": "Equations", "topics": [{"title": "Linear", "outcomes": ["Solve ax+b=c"], "difficulty": "beginner"},
                                       {"title": "Quadratic"}]},
    {"title": "Functions", "topics": [{"title": "Graphing", "estimated_minutes": 45}]}]}


def mk_subject(client, h, name="Math"):
    r = client.post("/api/v1/subjects", json={"name": name, "code": name[:3].upper()}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_subject_rbac_and_uniqueness(client, teacher_h, student_h):
    assert client.post("/api/v1/subjects", json={"name": "X"}, headers=student_h).status_code == 403
    mk_subject(client, teacher_h)
    assert client.post("/api/v1/subjects", json={"name": "Math"}, headers=teacher_h).status_code == 409
    assert len(client.get("/api/v1/subjects", headers=student_h).json()) == 1


def test_curriculum_create_tree_and_visibility(client, teacher_h, student_h, db):
    s = mk_subject(client, teacher_h)
    r = client.post("/api/v1/curricula", json={**TREE, "subject_id": s["id"]}, headers=teacher_h)
    assert r.status_code == 201, r.text
    cur = r.json()
    assert cur["status"] == "draft" and cur["version_number"] == 1
    assert [c["title"] for c in cur["chapters"]] == ["Equations", "Functions"]
    assert cur["chapters"][0]["topics"][0]["outcomes"] == ["Solve ax+b=c"]
    topics = client.get(f"/api/v1/curricula/{cur['id']}/topics", headers=teacher_h).json()
    assert [t["title"] for t in topics] == ["Linear", "Quadratic", "Graphing"]
    # drafts are invisible to students until approved
    assert client.get(f"/api/v1/curricula/{cur['id']}", headers=student_h).status_code == 404
    assert client.get("/api/v1/curricula", headers=student_h).json() == []
    from app.models import Curriculum
    import uuid
    c = db.get(Curriculum, uuid.UUID(cur["id"])); c.status = "approved"; db.commit()
    assert client.get(f"/api/v1/curricula/{cur['id']}", headers=student_h).status_code == 200


def test_curriculum_unknown_subject_404(client, teacher_h):
    import uuid
    r = client.post("/api/v1/curricula", json={"title": "x", "subject_id": str(uuid.uuid4())}, headers=teacher_h)
    assert r.status_code == 404


def test_progress_and_mastery_empty(client, student_h):
    p = client.get("/api/v1/learners/me/progress", headers=student_h).json()
    assert p["submissions_total"] == 0 and p["average_score_pct"] is None
    assert client.get("/api/v1/learners/me/mastery", headers=student_h).json() == []


def test_learner_profile_patch_validation(client, student_h, teacher_h):
    r = client.patch("/api/v1/learners/me/profile", json={"grade_level": "10", "weekly_study_minutes": 120}, headers=student_h)
    assert r.status_code == 200 and r.json()["weekly_study_minutes"] == 120
    assert client.patch("/api/v1/learners/me/profile", json={"weekly_study_minutes": -5}, headers=student_h).status_code == 422
    assert client.get("/api/v1/learners/me/profile", headers=teacher_h).status_code == 403


def test_get_db_rolls_back_on_exception(Session):
    """Transaction boundary: work done before an exception must not persist."""
    import app.database.session as sess
    orig = sess.get_session_factory
    sess.get_session_factory = lambda: Session
    try:
        gen = get_db()
        db = next(gen)
        db.add(Subject(name="Ghost"))
        db.flush()
        with pytest.raises(RuntimeError):
            gen.throw(RuntimeError("boom"))
    finally:
        sess.get_session_factory = orig
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Subject)) == 0


def test_role_seed_idempotent(db):
    from app.services.bootstrap import ensure_roles
    ensure_roles(db); ensure_roles(db); db.commit()
    assert db.scalar(select(func.count()).select_from(Role)) == 4


def test_validation_error_envelope(client, teacher_h):
    r = client.post("/api/v1/curricula", json={"title": ""}, headers=teacher_h)
    body = r.json()["error"]
    assert r.status_code == 422 and body["code"] == "validation_error" and isinstance(body["details"], list)
