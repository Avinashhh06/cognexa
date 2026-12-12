from tests.conftest import MCQ

A = "/api/v1/assignments"


def _create_and_publish(client, teacher_h, title: str):
    r = client.post(A, json={"title": title, "questions": [MCQ]}, headers=teacher_h)
    assert r.status_code == 201, r.text
    asgn = r.json()
    pub = client.post(f"{A}/{asgn['id']}/publish", json={}, headers=teacher_h)
    assert pub.status_code == 200, pub.text
    return asgn


def _submit_mcq(client, student_h, asgn_id: str, option_index: int = 1):
    detail = client.get(f"{A}/{asgn_id}", headers=student_h)
    assert detail.status_code == 200, detail.text
    q = detail.json()["questions"][0]
    sub = client.post(
        f"{A}/{asgn_id}/submit",
        json={"answers": [{"question_id": q["id"], "selected_option_ids": [q["options"][option_index]["id"]]}]},
        headers=student_h,
    )
    assert sub.status_code == 201, sub.text
    return sub.json()


def test_evaluate_and_list_results_include_assignment_metadata(client, teacher_h, student_h):
    a1 = _create_and_publish(client, teacher_h, "Algebra Diagnostic Quiz")
    a2 = _create_and_publish(client, teacher_h, "Geometry Mid-Term")

    sub1 = _submit_mcq(client, student_h, a1["id"], option_index=1)
    sub2 = _submit_mcq(client, student_h, a2["id"], option_index=0)

    ev1_r = client.post(f"/api/v1/submissions/{sub1['id']}/evaluate", headers=student_h)
    assert ev1_r.status_code == 200, ev1_r.text
    ev1 = ev1_r.json()
    assert ev1["assignment_id"] == a1["id"]
    assert ev1["assignment_title"] == "Algebra Diagnostic Quiz"
    assert ev1["submitted_at"] == sub1["submitted_at"]
    assert ev1["submission_status"] == "evaluated"

    ev2_r = client.post(f"/api/v1/submissions/{sub2['id']}/evaluate", headers=teacher_h)
    assert ev2_r.status_code == 200, ev2_r.text
    ev2 = ev2_r.json()
    assert ev2["assignment_id"] == a2["id"]
    assert ev2["assignment_title"] == "Geometry Mid-Term"
    assert ev2["submitted_at"] == sub2["submitted_at"]
    assert ev2["submission_status"] == "evaluated"

    results_r = client.get("/api/v1/learners/me/results", headers=student_h)
    assert results_r.status_code == 200, results_r.text
    results = results_r.json()
    assert len(results) == 2

    by_id = {row["id"]: row for row in results}
    assert by_id[ev1["id"]]["assignment_id"] == a1["id"]
    assert by_id[ev1["id"]]["assignment_title"] == "Algebra Diagnostic Quiz"
    assert by_id[ev1["id"]]["submitted_at"] == sub1["submitted_at"]
    assert by_id[ev1["id"]]["submission_status"] == "evaluated"

    assert by_id[ev2["id"]]["assignment_id"] == a2["id"]
    assert by_id[ev2["id"]]["assignment_title"] == "Geometry Mid-Term"
    assert by_id[ev2["id"]]["submitted_at"] == sub2["submitted_at"]
    assert by_id[ev2["id"]]["submission_status"] == "evaluated"
