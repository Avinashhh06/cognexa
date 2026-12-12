import uuid

from tests.conftest import ESSAY, MCQ

A = "/api/v1/assignments"


def create(client, h, **kw):
    body = {"title": "Quiz 1", "questions": [MCQ, ESSAY], **kw}
    r = client.post(A, json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_student_cannot_create(client, student_h):
    assert client.post(A, json={"title": "x", "questions": [MCQ]}, headers=student_h).status_code == 403


def test_create_computes_max_score_and_shows_keys_to_author(client, teacher_h):
    a = create(client, teacher_h)
    assert a["status"] == "draft" and a["max_score"] == 7
    mcq = a["questions"][0]
    assert [o["is_correct"] for o in mcq["options"]] == [False, True, False]
    assert a["questions"][1]["reference_answer"] == "Mass attracts mass."


def test_question_validation(client, teacher_h):
    bad = [
        {**MCQ, "options": [{"text": "a"}, {"text": "b"}]},  # no correct
        {**MCQ, "options": [{"text": "a", "is_correct": True}, {"text": "b", "is_correct": True}]},  # two correct
        {**ESSAY, "options": [{"text": "a"}]},  # essay w/ options
        {**MCQ, "points": 0},
    ]
    for q in bad:
        r = client.post(A, json={"title": "x", "questions": [q]}, headers=teacher_h)
        assert r.status_code == 422, q
    assert client.post(A, json={"title": "x", "questions": []}, headers=teacher_h).status_code == 422


def test_unpublished_hidden_from_students(client, teacher_h, student_h):
    a = create(client, teacher_h)
    assert client.get(f"{A}/{a['id']}", headers=student_h).status_code == 404
    assert client.get(A, headers=student_h).json() == []


def test_published_student_view_hides_answers(client, teacher_h, student_h):
    a = create(client, teacher_h)
    p = client.post(f"{A}/{a['id']}/publish", json={}, headers=teacher_h)
    assert p.status_code == 200 and p.json()["status"] == "published"
    r = client.get(f"{A}/{a['id']}", headers=student_h)
    assert r.status_code == 200
    raw = r.text
    assert "is_correct" not in raw and "reference_answer" not in raw and "explanation" not in raw
    assert len(client.get(A, headers=student_h).json()) == 1


def test_only_owner_can_publish_or_edit(client, db, teacher_h, student_h):
    from tests.conftest import auth, make_user
    a = create(client, teacher_h)
    make_user(db, "t2@example.com", "teacher")
    other = auth(client, "t2@example.com")
    assert client.post(f"{A}/{a['id']}/publish", json={}, headers=other).status_code == 404
    assert client.patch(f"{A}/{a['id']}", json={"title": "hack"}, headers=other).status_code == 404
    assert client.post(f"{A}/{a['id']}/publish", json={}, headers=student_h).status_code == 403


def test_published_assignment_not_editable(client, teacher_h):
    a = create(client, teacher_h)
    assert client.patch(f"{A}/{a['id']}", json={"title": "New"}, headers=teacher_h).json()["title"] == "New"
    client.post(f"{A}/{a['id']}/publish", json={}, headers=teacher_h)
    assert client.patch(f"{A}/{a['id']}", json={"title": "Again"}, headers=teacher_h).status_code == 409


def _published(client, teacher_h):
    a = create(client, teacher_h)
    client.post(f"{A}/{a['id']}/publish", json={}, headers=teacher_h)
    return a


def test_submit_and_access_control(client, teacher_h, student_h, student2_h):
    a = _published(client, teacher_h)
    mcq = a["questions"][0]
    opt = mcq["options"][1]["id"]
    body = {"answers": [{"question_id": mcq["id"], "selected_option_ids": [opt]},
                        {"question_id": a["questions"][1]["id"], "answer_text": "Things fall."}]}
    r = client.post(f"{A}/{a['id']}/submit", json=body, headers=student_h)
    assert r.status_code == 201, r.text
    sub = r.json()
    assert sub["attempt_number"] == 1 and sub["status"] == "submitted" and len(sub["answers"]) == 2
    assert client.get(f"/api/v1/submissions/{sub['id']}", headers=student_h).status_code == 200
    assert client.get(f"/api/v1/submissions/{sub['id']}", headers=teacher_h).status_code == 200
    # another student must not read it
    assert client.get(f"/api/v1/submissions/{sub['id']}", headers=student2_h).status_code == 404
    # second attempt increments
    assert client.post(f"{A}/{a['id']}/submit", json=body, headers=student_h).json()["attempt_number"] == 2


def test_submit_validation(client, teacher_h, student_h):
    a = _published(client, teacher_h)
    q0, q1 = a["questions"]
    bogus = str(uuid.uuid4())
    cases = [
        {"answers": [{"question_id": bogus, "answer_text": "x"}]},
        {"answers": [{"question_id": q0["id"], "selected_option_ids": [bogus]}]},
        {"answers": [{"question_id": q1["id"], "answer_text": "a"}, {"question_id": q1["id"], "answer_text": "b"}]},
        {"answers": [{"question_id": q0["id"], "selected_option_ids": [o["id"] for o in q0["options"][:2]]}]},
    ]
    for c in cases:
        assert client.post(f"{A}/{a['id']}/submit", json=c, headers=student_h).status_code == 409, c
    assert client.post(f"{A}/{a['id']}/submit", json={"answers": []}, headers=student_h).status_code == 422


def test_cannot_submit_unpublished_or_as_teacher(client, teacher_h, student_h):
    a = create(client, teacher_h)
    body = {"answers": [{"question_id": a["questions"][1]["id"], "answer_text": "x"}]}
    assert client.post(f"{A}/{a['id']}/submit", json=body, headers=student_h).status_code == 404
    assert client.post(f"{A}/{a['id']}/submit", json=body, headers=teacher_h).status_code == 403


def test_deadline_enforced(client, teacher_h, student_h):
    a = create(client, teacher_h)
    client.post(f"{A}/{a['id']}/publish", json={"due_at": "2000-01-01T00:00:00Z"}, headers=teacher_h)
    body = {"answers": [{"question_id": a["questions"][1]["id"], "answer_text": "x"}]}
    assert client.post(f"{A}/{a['id']}/submit", json=body, headers=student_h).status_code == 409


def test_class_scoped_publication(client, db, teacher, teacher_h, student, student_h, student2_h):
    from app.models import ClassEnrollment, Institution, SchoolClass
    inst = Institution(name="S", slug="s"); db.add(inst); db.flush()
    c = SchoolClass(institution_id=inst.id, name="A", teacher_id=teacher.id); db.add(c); db.flush()
    db.add(ClassEnrollment(class_id=c.id, student_id=student.id)); db.commit()
    a = create(client, teacher_h)
    client.post(f"{A}/{a['id']}/publish", json={"class_id": str(c.id)}, headers=teacher_h)
    assert client.get(f"{A}/{a['id']}", headers=student_h).status_code == 200
    assert client.get(f"{A}/{a['id']}", headers=student2_h).status_code == 404


def test_cascade_delete_removes_children(db, client, teacher_h):
    from sqlalchemy import func, select
    from app.models import Assignment, AnswerKey, AssignmentQuestion, QuestionOption
    a = create(client, teacher_h)
    obj = db.get(Assignment, uuid.UUID(a["id"]))
    db.delete(obj); db.commit()
    for m in (AssignmentQuestion, QuestionOption, AnswerKey):
        assert db.scalar(select(func.count()).select_from(m)) == 0
