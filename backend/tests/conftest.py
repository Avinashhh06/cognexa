import os

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-test-secret-key-0123456789")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("QDRANT_IN_MEMORY", "true")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.database import Base, get_db
from app.main import create_app
from app.models import SchoolClass, ClassEnrollment, Institution, Membership
from app.repositories.users import UserRepository
from app.security.passwords import hash_password
from app.security.ratelimit import login_limiter
from app.services.bootstrap import ensure_roles

PASSWORD = "Str0ngPassw0rd!"


@pytest.fixture()
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def Session(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db(Session):
    with Session() as s:
        ensure_roles(s)
        s.commit()
        yield s


@pytest.fixture()
def client(Session, db):
    app = create_app()

    def _get_db():
        s = Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    login_limiter.reset()
    return TestClient(app, raise_server_exceptions=False)


def make_user(db, email, role, name="Test User"):
    u = UserRepository(db).create(email, name, hash_password(PASSWORD), [role])
    db.commit()
    return u


def login(client, email, password=PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


def auth(client, email) -> dict:
    return {"Authorization": f"Bearer {login(client, email)['access_token']}"}


@pytest.fixture()
def teacher(db):
    return make_user(db, "teacher@example.com", "teacher", "Tess Teacher")


@pytest.fixture()
def teacher_h(client, teacher):
    return auth(client, teacher.email)


@pytest.fixture()
def student(db):
    return make_user(db, "student@example.com", "student", "Sam Student")


@pytest.fixture()
def student_h(client, student):
    return auth(client, student.email)


@pytest.fixture()
def student2_h(client, db):
    u = make_user(db, "student2@example.com", "student", "Other Student")
    return auth(client, u.email)


@pytest.fixture()
def admin_h(client, db):
    u = make_user(db, "admin@example.com", "platform_admin", "Admin")
    return auth(client, u.email)


MCQ = {"question_type": "mcq", "prompt": "2+2?", "points": 2,
       "options": [{"text": "3"}, {"text": "4", "is_correct": True}, {"text": "5"}]}
ESSAY = {"question_type": "essay", "prompt": "Explain gravity.", "points": 5, "reference_answer": "Mass attracts mass."}
