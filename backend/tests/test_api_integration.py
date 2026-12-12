"""Integration tests: real FastAPI router + real LangGraph workflow + real engine; Account 1 pieces are in-memory fakes."""
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from app.agents.quality_safety import ElaborationItem, LLMElaboration
from app.agents.workflows.adaptive_learning_workflow import AdaptiveDeps
from app.api.adaptive_learning import create_adaptive_router
from tests.adaptive_learning.fixtures import AT_RISK, STRONG, ev, snap


class Access:
    def __init__(self, allowed): self.allowed = allowed
    async def can_view_learner(self, r, l): return (r, l) in self.allowed
class Snaps:
    def __init__(self, d): self.d = d
    async def get_snapshot(self, l): return self.d.get(l)
class Evid:
    def __init__(self, rows): self.rows = rows
    async def list_evidence(self, l, topics=None): return [r for r in self.rows if r.learner_id == l]
class LLM:
    def __init__(self, out): self.out = out
    async def generate_structured(self, *, prompt, response_model, timeout_s=20.0): return self.out


def make_client(llm=None, rows=()):
    deps = AdaptiveDeps(access=Access({("u1", "demo-a"), ("u1", "demo-b"), ("u1", "ghost")}),
                        snapshots=Snaps({"demo-a": snap(**AT_RISK), "demo-b": snap("demo-b", **STRONG)}), evidence=Evid(list(rows)), llm=llm)
    app = FastAPI()
    # stand-in for Account 1 auth: header -> user id. Real service must use its own auth dependency.
    app.include_router(create_adaptive_router(lambda: deps, _user), prefix="/api/v1")
    return TestClient(app)


def _user(x_user: str = Header(...)): return x_user
H = {"x-user": "u1"}


def test_report_ok_schema():
    r = make_client().get("/api/v1/learners/demo-a/adaptive-report", headers=H)
    b = r.json()
    assert r.status_code == 200 and b["status"] == "ok" and b["report"]["risk"]["level"] == "high"
    assert b["report"]["origin"] == "synthetic_demo" and b["report"]["limitations"]
    assert b["report"]["risk"]["model_estimate"]["provenance"] == "model_prediction"


def test_report_forbidden_and_no_leak():
    r = make_client().get("/api/v1/learners/demo-a/adaptive-report", headers={"x-user": "intruder"})
    assert r.status_code == 403 and "demo-a" not in r.text and "risk" not in r.text


def test_requester_header_required():
    assert make_client().get("/api/v1/learners/demo-a/adaptive-report").status_code == 422


def test_not_found_404():
    assert make_client().get("/api/v1/learners/ghost/adaptive-report", headers=H).status_code == 404


def test_bad_learner_id_422():
    c = make_client()
    assert c.get("/api/v1/learners/bad id!/adaptive-report", headers=H).status_code in (404, 422)
    assert c.get("/api/v1/learners/" + "a" * 65 + "/adaptive-report", headers=H).status_code == 422


def test_llm_ok_and_degraded():
    good = LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text="A short catch-up plan can help you get back on track.")])
    b = make_client(LLM(good)).get("/api/v1/learners/demo-a/adaptive-report?include_llm=true", headers=H).json()
    assert b["status"] == "ok" and any(r["llm_elaboration"] for r in b["report"]["recommendations"])
    bad = LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text="You will fail.")])
    b = make_client(LLM(bad)).get("/api/v1/learners/demo-a/adaptive-report?include_llm=true", headers=H).json()
    assert b["status"] == "degraded" and b["warnings"] and not any(r["llm_elaboration"] for r in b["report"]["recommendations"])


def test_study_plan_with_days_and_topics():
    r = make_client().get("/api/v1/learners/demo-a/study-plan?topics=algebra&topics=geometry&days=Mon&days=Wed&days=Fri&days=Sat", headers=H)
    p = r.json()["plan"]
    assert r.status_code == 200 and p["pace"] == "supported" and p["total_minutes"] == 25 * len(p["sessions"]) and p["sessions"][0]["day"] == "Mon"


def test_study_plan_bad_day_422():
    assert make_client().get("/api/v1/learners/demo-a/study-plan?days=Funday", headers=H).status_code == 422


def test_study_plan_forbidden():
    assert make_client().get("/api/v1/learners/demo-a/study-plan", headers={"x-user": "x"}).status_code == 403


def test_topic_evidence_flows_to_response():
    rows = ev("demo-b", "algebra", [0.9, 0.92, 0.95, 0.9, 0.93])
    b = make_client(rows=rows).get("/api/v1/learners/demo-b/adaptive-report?topic_id=algebra", headers=H).json()["report"]
    assert b["pace"]["pace"] == "accelerated" and b["difficulty"]["basis"] == "topic_assessment_evidence"
