"""End-to-end integration tests across Core, RAG, Inference Gateway, Agents, and Adaptive Learning."""
from __future__ import annotations

import uuid

from app.services.documents import reset_rag_service
from app.services.inference import Message, get_gateway
from app.schemas.curriculum import CurriculumCreate


def _create_subject(client, headers, name="Physics", code="PHY101"):
    r = client.post("/api/v1/subjects", json={"name": name, "code": code}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_inference_gateway_mock():
    gw = get_gateway()
    gen = gw.generate([Message(role="user", content="Explain Newton's first law.")])
    assert "[MOCK RESPONSE]" in gen.output

    from app.config import get_settings

    emb = gw.embed(["force and motion", "thermodynamics"])
    assert len(emb.vectors) == 2
    assert len(emb.vectors[0]) == get_settings().rag_embedding_dimension

    struct = gw.generate_structured([Message(role="user", content="Plan physics")], CurriculumCreate)
    assert struct.output.title
    assert len(struct.output.chapters) >= 1


def test_document_upload_ingest_rag_and_tutor_journey(client, teacher_h, student_h, db):
    from app.models import Institution, Membership, User
    from sqlalchemy import select

    reset_rag_service()
    inst = Institution(name="Test Academy", slug=f"test-acad-{uuid.uuid4().hex[:6]}", is_active=True)
    db.add(inst)
    db.flush()
    for u in db.scalars(select(User)).all():
        db.add(Membership(user_id=u.id, institution_id=inst.id, role="member"))
    db.commit()

    subj = _create_subject(client, teacher_h, name="Biology", code="BIO101")

    # 1. Teacher uploads & auto-ingests a biology study document
    content = (
        b"# Cell Biology\n\n"
        b"Mitochondria are double-membrane organelles known as the powerhouse of the cell because they generate ATP "
        b"through oxidative phosphorylation.\n\n"
        b"Ribosomes synthesize proteins by translating messenger RNA sequences.\n"
    )
    r = client.post(
        "/api/v1/documents",
        files={"file": ("cell_biology.md", content, "text/markdown")},
        data={"title": "Cell Biology Notes", "doc_type": "notes", "subject_id": subj["id"], "auto_ingest": "true"},
        headers=teacher_h,
    )
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "indexed"
    assert len(doc["versions"]) == 1

    # 2. Teacher queries RAG directly
    rq = client.post(
        "/api/v1/documents/rag/query",
        json={"query": "What do mitochondria generate?", "top_k": 5, "mode": "hybrid"},
        headers=teacher_h,
    )
    assert rq.status_code == 200, rq.text
    qdata = rq.json()
    assert qdata["sufficient_evidence"] is True
    assert len(qdata["citations"]) >= 1

    # 3. Student creates AI Tutor session and asks a grounded question
    ts = client.post("/api/v1/ai/tutor/sessions", json={"title": "Bio Help"}, headers=student_h)
    assert ts.status_code == 201, ts.text
    sess_id = ts.json()["id"]

    tm = client.post(
        f"/api/v1/ai/tutor/sessions/{sess_id}/messages",
        json={"question": "What do mitochondria generate?", "document_ids": [doc["id"]]},
        headers=student_h,
    )
    assert tm.status_code == 200, tm.text
    msg = tm.json()
    assert msg["role"] == "assistant"
    assert len(msg["citations"]) >= 1

    # 4. Teacher deletes document
    rd = client.delete(f"/api/v1/documents/{doc['id']}", headers=teacher_h)
    assert rd.status_code == 204


def test_ai_curriculum_assignment_submission_evaluation_and_adaptive_flow(client, teacher_h, student_h, admin_h, db):
    subj = _create_subject(client, teacher_h, name="Mathematics", code="MATH201")

    # 1. AI Curriculum Generation (creates draft)
    rc = client.post(
        "/api/v1/ai/curricula/generate",
        json={
            "subject_id": subj["id"],
            "subject_name": "Mathematics",
            "grade_level": "Grade 10",
            "learning_objectives": ["Understand quadratic equations"],
        },
        headers=teacher_h,
    )
    assert rc.status_code == 201, rc.text
    cur = rc.json()
    assert cur["status"] == "draft"

    # 2. Teacher approves curriculum
    rev = client.post(
        f"/api/v1/curricula/{cur['id']}/review",
        json={"decision": "approved", "comment": "Looks great"},
        headers=teacher_h,
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["status"] == "approved"

    # Get topic id from curriculum
    cur_detail = client.get(f"/api/v1/curricula/{cur['id']}/topics", headers=teacher_h)
    assert cur_detail.status_code == 200
    topic_id = cur_detail.json()[0]["id"]

    # 3. AI Assignment Generation (creates draft)
    ra = client.post(
        "/api/v1/ai/assignments/generate",
        json={
            "topic_id": topic_id,
            "topic_title": "Quadratic Equations",
            "grade_level": "Grade 10",
            "difficulty": "intermediate",
            "question_count": 3,
        },
        headers=teacher_h,
    )
    assert ra.status_code == 201, ra.text
    asgn = ra.json()
    assert asgn["status"] == "draft"
    assert len(asgn["questions"]) >= 1

    # 4. Teacher approves/publishes assignment
    rev_a = client.post(
        f"/api/v1/assignments/{asgn['id']}/review",
        json={"decision": "approved"},
        headers=teacher_h,
    )
    assert rev_a.status_code == 200, rev_a.text
    assert rev_a.json()["status"] == "published"

    # 5. Student onboarding & engagement snapshot
    ro = client.post(
        "/api/v1/ai/onboarding",
        json={"grade_level": "HighSchool", "weekly_study_minutes": 360, "subject_interests": ["Mathematics"]},
        headers=student_h,
    )
    assert ro.status_code == 200, ro.text
    assert ro.json()["status"] == "ok"

    # 6. Student submits assignment
    # Fetch student view of assignment
    asgn_student = client.get(f"/api/v1/assignments/{asgn['id']}", headers=student_h)
    assert asgn_student.status_code == 200, asgn_student.text
    qs = asgn_student.json()["questions"]
    answers = []
    for q in qs:
        if q["question_type"] in ("mcq", "true_false", "multi_select"):
            # Student should NOT see is_correct
            assert "is_correct" not in q["options"][0]
            answers.append({"question_id": q["id"], "selected_option_ids": [q["options"][0]["id"]]})
        else:
            answers.append({"question_id": q["id"], "answer_text": "Quadratic equations model parabolic trajectories."})

    sub_r = client.post(
        f"/api/v1/assignments/{asgn['id']}/submit",
        json={"answers": answers},
        headers=student_h,
    )
    assert sub_r.status_code == 201, sub_r.text
    sub_id = sub_r.json()["id"]

    # 7. Evaluate submission
    ev_r = client.post(f"/api/v1/submissions/{sub_id}/evaluate", headers=teacher_h)
    assert ev_r.status_code == 200, ev_r.text
    ev_data = ev_r.json()
    assert ev_data["max_score"] > 0
    assert len(ev_data["feedback"]) == len(qs)

    # 8. Student checks results & mastery
    res_r = client.get("/api/v1/learners/me/results", headers=student_h)
    assert res_r.status_code == 200
    assert len(res_r.json()) == 1

    mast_r = client.get("/api/v1/learners/me/mastery", headers=student_h)
    assert mast_r.status_code == 200
    assert len(mast_r.json()) == 1

    # 9. Adaptive report & study plan
    me = client.get("/api/v1/auth/me", headers=student_h).json()
    ar = client.get(f"/api/v1/learners/{me['id']}/adaptive-report", headers=student_h)
    assert ar.status_code == 200, ar.text
    assert ar.json()["learner_id"] == me["id"]

    sp = client.post("/api/v1/study-plans/generate", json={"available_hours_per_week": 6.0}, headers=student_h)
    assert sp.status_code == 201, sp.text
    assert sp.json()["is_active"] is True

    # 10. Admin overview & agent runs
    ov = client.get("/api/v1/admin/overview", headers=admin_h)
    assert ov.status_code == 200, ov.text
    assert ov.json()["counts"]["agent_runs"] >= 3

    runs = client.get("/api/v1/ai/runs", headers=admin_h)
    assert runs.status_code == 200
    assert len(runs.json()) >= 3
