"""Guardrails AI adapter around the deterministic safety checks. Optional dependency (requirements-dev/ci).

Usage: guard = build_guard(); guard.validate(text, metadata={"report": report, "code": "ATTENDANCE_RECOVERY"})
No hub validators are used (they need network + API keys); the rule logic is ours (quality_safety.py).
"""
from __future__ import annotations

from guardrails import Guard, OnFailAction
from guardrails.validators import FailResult, PassResult, Validator, register_validator

from .quality_safety import ElaborationItem, LLMElaboration, check_elaboration


@register_validator(name="cognexa/safe-learner-text", data_type="string")
class SafeLearnerText(Validator):
    def _validate(self, value, metadata):
        report, code = (metadata or {}).get("report"), (metadata or {}).get("code")
        if report is None or code is None:
            return FailResult(error_message="metadata must include report and code (fail closed)")
        v = check_elaboration(report, LLMElaboration(items=[ElaborationItem(code=code, text=value[:2000])]))
        return PassResult() if not v else FailResult(error_message="; ".join(v))


def build_guard(on_fail=OnFailAction.EXCEPTION) -> Guard:
    return Guard().use(SafeLearnerText(on_fail=on_fail))
