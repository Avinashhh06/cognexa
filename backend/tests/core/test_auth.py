from app.models import ClassEnrollment, Institution, SchoolClass
from tests.conftest import PASSWORD, auth, login, make_user


def reg(client, email="new@example.com", **kw):
    body = {"email": email, "password": PASSWORD, "full_name": "New User", **kw}
    return client.post("/api/v1/auth/register", json=body)


def test_register_creates_student_and_profile(client, db):
    r = reg(client)
    assert r.status_code == 201
    body = r.json()
    assert body["roles"] == ["student"] and "password" not in str(body) and "password_hash" not in body
    h = auth(client, "new@example.com")
    assert client.get("/api/v1/learners/me/profile", headers=h).status_code == 200


def test_register_duplicate_conflict(client):
    assert reg(client).status_code == 201
    r = reg(client, "NEW@example.com")  # case-insensitive
    assert r.status_code == 409 and r.json()["error"]["code"] == "conflict"


def test_register_weak_password_validation(client):
    r = client.post("/api/v1/auth/register", json={"email": "a@b.co", "password": "allletters!!", "full_name": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_register_rejects_unknown_fields_and_privileged_roles(client):
    assert reg(client, role="platform_admin").status_code == 422
    assert reg(client, is_active=True).status_code == 422


def test_self_register_teacher_forbidden_by_default(client):
    r = reg(client, role="teacher")
    assert r.status_code == 403


def test_login_and_me(client, student):
    tok = login(client, student.email)
    assert tok["token_type"] == "bearer" and tok["expires_in"] > 0
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert r.status_code == 200 and r.json()["email"] == student.email


def test_login_bad_password_generic_error(client, student):
    r = client.post("/api/v1/auth/login", json={"email": student.email, "password": "wrong-password-1"})
    r2 = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"})
    assert r.status_code == r2.status_code == 401
    assert r.json()["error"]["message"] == r2.json()["error"]["message"]


def test_login_failure_audited_despite_error(client, student, db):
    from sqlalchemy import select
    from app.models import AuditLog
    client.post("/api/v1/auth/login", json={"email": student.email, "password": "wrong-password-1"})
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed")) is not None


def test_login_rate_limited(client, student, monkeypatch):
    monkeypatch.setattr('app.security.ratelimit.time.time', lambda: 1_000_000.0)  # pin window: no boundary flake
    codes = [client.post("/api/v1/auth/login", json={"email": student.email, "password": "bad-password-1"}).status_code
             for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_token_cannot_be_used_as_access(client, student):
    tok = login(client, student.email)
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok['refresh_token']}"})
    assert r.status_code == 401


def test_refresh_rotates_and_reuse_revokes_family(client, student):
    t1 = login(client, student.email)
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r.status_code == 200
    t2 = r.json()
    assert t2["refresh_token"] != t1["refresh_token"]
    # replaying the old token => rejected AND the new one is killed
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t1["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401


def test_logout_invalidates_refresh(client, student):
    t = login(client, student.email)
    h = {"Authorization": f"Bearer {t['access_token']}"}
    assert client.post("/api/v1/auth/logout", json={"refresh_token": t["refresh_token"]}, headers=h).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_inactive_user_rejected(client, db, student):
    h = auth(client, student.email)
    student.is_active = False
    db.merge(student)
    db.commit()
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_error_envelope_and_request_id(client):
    r = client.get("/api/v1/auth/me", headers={"X-Request-ID": "abc123"})
    body = r.json()["error"]
    assert r.headers["X-Request-ID"] == "abc123" and body["request_id"] == "abc123" and body["code"] == "unauthenticated"


def test_user_visibility(client, student, student2_h, teacher_h, admin_h):
    sid = str(student.id)
    assert client.get(f"/api/v1/users/{sid}", headers=student2_h).status_code == 404  # no leakage
    assert client.get(f"/api/v1/users/{sid}", headers=teacher_h).status_code == 404  # not their student
    assert client.get(f"/api/v1/users/{sid}", headers=admin_h).status_code == 200


def test_teacher_sees_own_enrolled_student(client, db, student, teacher, teacher_h):
    inst = Institution(name="School", slug="school")
    db.add(inst); db.flush()
    c = SchoolClass(institution_id=inst.id, name="10A", teacher_id=teacher.id)
    db.add(c); db.flush()
    db.add(ClassEnrollment(class_id=c.id, student_id=student.id)); db.commit()
    assert client.get(f"/api/v1/users/{student.id}", headers=teacher_h).status_code == 200


def test_patch_me(client, student_h):
    r = client.patch("/api/v1/users/me", json={"full_name": "Renamed"}, headers=student_h)
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed"
    assert client.patch("/api/v1/users/me", json={"email": "x@y.co"}, headers=student_h).status_code == 422


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
