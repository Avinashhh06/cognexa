import asyncio
import pytest
from app.adaptive_learning.engine import build_report
from app.adaptive_learning.mastery import track_progress
from app.agents.quality_safety import ElaborationItem, LLMElaboration, check_elaboration, check_report
from app.agents.workflows.adaptive_learning_workflow import AdaptiveDeps, run_adaptive_learning
from tests.adaptive_learning.fixtures import AT_RISK, STRONG, ev, snap

run = asyncio.run


class Access:
    def __init__(self, allowed): self.allowed = allowed
    async def can_view_learner(self, requester_id, learner_id): return (requester_id, learner_id) in self.allowed

class Boom(Access):
    async def can_view_learner(self, *a): raise RuntimeError("down")

class Snaps:
    def __init__(self, d): self.d = d; self.calls = []
    async def get_snapshot(self, lid): self.calls.append(lid); return self.d.get(lid)

class Evid:
    def __init__(self, rows): self.rows = rows
    async def list_evidence(self, lid, topics=None): return self.rows  # may wrongly include others: workflow must filter

class LLM:
    def __init__(self, outputs): self.outputs, self.n, self.prompts = list(outputs), 0, []
    async def generate_structured(self, *, prompt, response_model, timeout_s=20.0):
        self.prompts.append(prompt); o = self.outputs[min(self.n, len(self.outputs) - 1)]; self.n += 1
        if isinstance(o, Exception): raise o
        return o

def deps(llm=None, evidence=(), snaps=None, access=None, **kw):
    return AdaptiveDeps(access=access or Access({("u1", "demo-a")}), snapshots=Snaps(snaps or {"demo-a": snap(**AT_RISK)}),
                        evidence=Evid(list(evidence)), llm=llm, **kw)

def good(code="ATTENDANCE_RECOVERY"): return LLMElaboration(items=[ElaborationItem(code=code, text="A short catch-up plan for missed sessions can help you get back on track.")])


# ---------------- safety validators
def test_elaboration_ok():
    assert check_elaboration(build_report(snap(**AT_RISK)), good()) == []

@pytest.mark.parametrize("text,frag", [
    ("You will fail this course.", "prediction"),
    ("As a Kuwaiti student you should attend more.", "sensitive"),
    ("As a girl, you should attend more.", "sensitive"),
    ("You have mastered the topic already.", "mastery"),
    ("You are a lazy student.", "labelling"),
    ("Attend 12 more sessions.", "not in evidence"),
    ("Hello demo-a, attend more.", "leaks learner id"),
    ("x" * 500, "too long"),
])
def test_elaboration_violations(text, frag):
    v = check_elaboration(build_report(snap(**AT_RISK)), LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text=text)]))
    assert any(frag in x for x in v), v

def test_elaboration_unknown_code_and_duplicate_and_other_learner():
    r = build_report(snap(**AT_RISK))
    assert any("unknown" in x for x in check_elaboration(r, good("MADE_UP")))
    dup = LLMElaboration(items=good().items * 2)
    assert any("duplicate" in x for x in check_elaboration(r, dup))
    t = LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text="Like demo-zzz you should attend.")])
    assert any("another learner" in x for x in check_elaboration(r, t, {"demo-zzz"}))

def test_mastery_claim_allowed_only_with_evidence():
    prog = track_progress("demo-a", ev("demo-a", "t", [0.9, 0.9, 0.9]))
    r = build_report(snap(**STRONG), progress=prog)
    code = r.recommendations[0].code
    t = LLMElaboration(items=[ElaborationItem(code=code, text="You have mastered this already.")])
    assert not any("mastery" in x for x in check_elaboration(r, t))

def test_check_report_clean_on_valid():
    assert check_report(build_report(snap(**AT_RISK))) == []


# ---------------- workflow
def test_no_llm_path():
    out = run(run_adaptive_learning(deps(), requester_id="u1", learner_id="demo-a"))
    assert out["status"] == "ok" and out["report"].risk.level == "high"
    assert all(r.llm_elaboration is None for r in out["report"].recommendations)

def test_forbidden_does_not_touch_data():
    d = deps(access=Access(set()))
    out = run(run_adaptive_learning(d, requester_id="intruder", learner_id="demo-a"))
    assert out["status"] == "forbidden" and "report" not in out and d.snapshots.calls == []

def test_access_check_failure_fails_closed():
    out = run(run_adaptive_learning(deps(access=Boom(set())), requester_id="u1", learner_id="demo-a"))
    assert out["status"] == "forbidden"

def test_not_found():
    out = run(run_adaptive_learning(deps(access=Access({("u1", "ghost")})), requester_id="u1", learner_id="ghost"))
    assert out["status"] == "not_found"

def test_snapshot_mismatch_blocked():
    d = deps(snaps={"demo-a": snap("demo-OTHER", **AT_RISK)})
    assert run(run_adaptive_learning(d, requester_id="u1", learner_id="demo-a"))["status"] == "forbidden"

def test_foreign_evidence_filtered_not_leaked():
    rows = ev("demo-a", "t", [0.9, 0.9, 0.9]) + ev("someone-else", "secret", [0.1] * 5)
    out = run(run_adaptive_learning(deps(evidence=rows), requester_id="u1", learner_id="demo-a"))
    assert [p.topic_id for p in out["report"].topic_progress] == ["t"]

def test_llm_success():
    llm = LLM([good()])
    out = run(run_adaptive_learning(deps(llm), requester_id="u1", learner_id="demo-a", use_llm=True))
    r = next(x for x in out["report"].recommendations if x.code == "ATTENDANCE_RECOVERY")
    assert out["status"] == "ok" and r.llm_elaboration and r.llm_provenance == "llm_generated" and r.provenance.value == "derived_deterministic"
    assert "demo-a" not in llm.prompts[0] and "Kuwait" not in llm.prompts[0]

def test_llm_bad_then_good_retries_once():
    llm = LLM([LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text="You will fail.")]), good()])
    out = run(run_adaptive_learning(deps(llm), requester_id="u1", learner_id="demo-a", use_llm=True))
    assert out["status"] == "ok" and llm.n == 2 and "rejected" in llm.prompts[1]

def test_llm_always_bad_bounded_and_degrades():
    llm = LLM([LLMElaboration(items=[ElaborationItem(code="ATTENDANCE_RECOVERY", text="You will fail.")])])
    out = run(run_adaptive_learning(deps(llm, max_llm_attempts=2), requester_id="u1", learner_id="demo-a", use_llm=True))
    assert out["status"] == "degraded" and llm.n == 2
    assert all(r.llm_elaboration is None for r in out["report"].recommendations) and out["report"].recommendations

def test_llm_error_degrades():
    llm = LLM([TimeoutError("t")])
    out = run(run_adaptive_learning(deps(llm), requester_id="u1", learner_id="demo-a", use_llm=True))
    assert out["status"] == "degraded" and llm.n == 2 and out["report"].risk.level == "high"

def test_use_llm_without_gateway_is_deterministic():
    assert run(run_adaptive_learning(deps(None), requester_id="u1", learner_id="demo-a", use_llm=True))["status"] == "ok"

def test_two_learners_isolated():
    d = AdaptiveDeps(access=Access({("u1", "demo-a"), ("u1", "demo-b")}), snapshots=Snaps({"demo-a": snap(**AT_RISK), "demo-b": snap("demo-b", **STRONG)}), evidence=Evid([]))
    a = run(run_adaptive_learning(d, requester_id="u1", learner_id="demo-a"))["report"]
    b = run(run_adaptive_learning(d, requester_id="u1", learner_id="demo-b"))["report"]
    assert a.learner_id == "demo-a" and b.learner_id == "demo-b" and a.risk.level != b.risk.level
