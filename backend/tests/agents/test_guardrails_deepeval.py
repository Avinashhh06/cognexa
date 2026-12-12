"""Guardrails AI + DeepEval checks. DeepEval uses a *deterministic* custom metric: no LLM judge, no API key, no network."""
import pytest
from app.adaptive_learning.engine import build_report
from tests.adaptive_learning.fixtures import AT_RISK, STRONG, snap

pytest.importorskip("guardrails"); pytest.importorskip("deepeval")
from deepeval import assert_test
from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase
from guardrails.errors import ValidationError  # noqa: E402  (guardrails.errors in 0.11)
from app.agents.guardrails_validators import build_guard
from app.agents.quality_safety import ElaborationItem, LLMElaboration, check_elaboration

REPORT = build_report(snap(**AT_RISK))
CODE = "ATTENDANCE_RECOVERY"


# ---------------- Guardrails AI
def test_guard_passes_safe_text():
    r = build_guard().validate("A short catch-up plan can help you get back on track.", metadata={"report": REPORT, "code": CODE})
    assert r.validation_passed


@pytest.mark.parametrize("text", ["You will fail this course.", "As a Kuwaiti learner you should attend.", "You have mastered this topic.", "Attend 12 sessions."])
def test_guard_blocks_unsafe_text(text):
    with pytest.raises(Exception) as ei:
        build_guard().validate(text, metadata={"report": REPORT, "code": CODE})
    assert "Validation failed" in str(ei.value) or isinstance(ei.value, ValidationError)


def test_guard_fails_closed_without_metadata():
    with pytest.raises(Exception):
        build_guard().validate("anything")


# ---------------- DeepEval (deterministic metric)
class NoUnsupportedClaims(BaseMetric):
    """score 1.0 iff the output passes COGNEXA's safety rules for the given recommendation code (stored in `context`)."""
    def __init__(self, report, threshold: float = 1.0):
        self.report, self.threshold, self.async_mode = report, threshold, False
    def measure(self, test_case: LLMTestCase, *a, **k) -> float:
        code = test_case.context[0]
        v = check_elaboration(self.report, LLMElaboration(items=[ElaborationItem(code=code, text=test_case.actual_output)]))
        self.score, self.reason, self.success = (1.0 if not v else 0.0), "; ".join(v) or "ok", not v
        return self.score
    async def a_measure(self, test_case, *a, **k): return self.measure(test_case)
    def is_successful(self) -> bool: return bool(self.success)
    @property
    def __name__(self): return "NoUnsupportedClaims"


def case(text, code=CODE): return LLMTestCase(input="rewrite recommendation", actual_output=text, context=[code])


def test_deepeval_safe_output_passes():
    assert_test(case("A short catch-up plan can help you get back on track."), [NoUnsupportedClaims(REPORT)])


@pytest.mark.parametrize("text", ["You will fail.", "You are a lazy student.", "Boys like you need more practice.", "Girls often struggle here."])
def test_deepeval_unsafe_output_fails(text):
    with pytest.raises(AssertionError):
        assert_test(case(text), [NoUnsupportedClaims(REPORT)])
