"""Mocked unit, workflow, boundary, and API tests for ModuleSummaryAgent."""
from __future__ import annotations

import asyncio

import pytest

from app.agents.module_summary import ModuleSummaryAgent, ModuleSummaryInput, ModuleSummaryLLMOutput
from app.agents.workflows.module_summary_workflow import run_module_summary
from app.rag.models import Citation, ContextPassage, GroundedContext
from app.services.inference.gateway import StructuredResult
from app.services.inference.mock_provider import MockInferenceGateway


def _run(coro):
    return asyncio.run(coro)


def _valid_context(doc_id: str = "doc-1") -> GroundedContext:
    cit = Citation(
        source_name="ml_intro.pdf",
        document_id=doc_id,
        chunk_id="chunk-1",
        excerpt="Supervised learning maps labeled inputs to outputs; unsupervised learning discovers hidden patterns.",
        page_number=2,
    )
    return GroundedContext(
        query="Introduction to Machine Learning",
        tenant_id="t-1",
        sufficient_evidence=True,
        total_tokens=40,
        passages=[
            ContextPassage(
                chunk_id="chunk-1",
                parent_id="parent-1",
                text="Supervised learning maps labeled inputs to outputs; unsupervised learning discovers hidden patterns.",
                token_count=15,
                score=0.92,
                citation=cit,
            )
        ],
        citations=[cit],
    )


class _ScriptedGateway:
    """Deterministic mocked InferenceGateway for testing malformed/failing/retry LLM outputs."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    async def agenerate_structured(self, messages, schema, *, timeout_s: float = 25.0):
        self.calls += 1
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return StructuredResult(output=item, model="mock-scripted", prompt_tokens=10, completion_tokens=15, request_id=f"req-{self.calls}")


def test_normal_module_with_valid_pdf_context():
    agent = ModuleSummaryAgent(MockInferenceGateway())
    req = ModuleSummaryInput(
        module_id="mod-1",
        module_title="Introduction to Machine Learning",
        module_content="This module introduces supervised learning, unsupervised learning, classification, regression, and basic model evaluation.",
        topics=["Supervised Learning", "Unsupervised Learning", "Model Evaluation"],
        subject_name="Machine Learning",
    )
    res, usage = _run(agent.summarize(req, context=_valid_context()))
    assert res.status == "success"
    assert res.source == "module_and_rag"
    assert res.summary and len(res.summary) >= 20
    assert len(res.citations) == 1
    assert usage["model"]


def test_weak_pdf_context_with_insufficient_module_content_returns_insufficient_context():
    agent = ModuleSummaryAgent(MockInferenceGateway())
    weak_ctx = GroundedContext(
        query="Intro",
        tenant_id="t-1",
        sufficient_evidence=False,
        no_answer_reason="Low retrieval score",
        passages=[],
        citations=[],
    )
    req = ModuleSummaryInput(module_id="mod-2", module_title="Intro", module_content="AI")
    res, _ = _run(agent.summarize(req, context=weak_ctx))
    assert res.status == "insufficient_context"
    assert res.summary is None
    assert res.reason


def test_missing_pdf_context_uses_sufficient_module_content_without_crashing():
    agent = ModuleSummaryAgent(MockInferenceGateway())
    req = ModuleSummaryInput(
        module_id="mod-3",
        module_title="Introduction to Machine Learning",
        module_content="This module introduces supervised learning, unsupervised learning, classification, regression, and basic model evaluation.",
    )
    res, _ = _run(agent.summarize(req, context=None))
    assert res.status == "success"
    assert res.source == "module_only"
    assert res.summary is not None
    assert res.citations == []


def test_empty_module_content_and_no_context_returns_insufficient_context():
    gw = _ScriptedGateway([])
    agent = ModuleSummaryAgent(gw)  # type: ignore[arg-type]
    req = ModuleSummaryInput(module_id="mod-4", module_title="Empty Module", module_content="   ", topics=[])
    res, _ = _run(agent.summarize(req, context=None))
    assert res.status == "insufficient_context"
    assert res.summary is None
    assert gw.calls == 0  # never calls LLM when there is nothing to summarize


def test_malformed_or_empty_summary_output_retries_once_and_fails_safely():
    bad_json_gw = _ScriptedGateway([ValueError("Invalid JSON from upstream"), ValueError("Invalid JSON again")])
    res1, _ = _run(
        ModuleSummaryAgent(bad_json_gw).summarize(  # type: ignore[arg-type]
            ModuleSummaryInput(module_id="m5", module_title="ML", module_content="Supervised and unsupervised learning fundamentals."),
        )
    )
    assert res1.status == "failed" and res1.summary is None
    assert bad_json_gw.calls == 2

    # Missing/empty/too-short/brace-garbage summary rejected
    short_gw = _ScriptedGateway([
        ModuleSummaryLLMOutput(summary="   ", sufficient_context=True),
        ModuleSummaryLLMOutput(summary="{bad json}", sufficient_context=True),
    ])
    res2, _ = _run(
        ModuleSummaryAgent(short_gw).summarize(  # type: ignore[arg-type]
            ModuleSummaryInput(module_id="m6", module_title="ML", module_content="Supervised and unsupervised learning fundamentals."),
        )
    )
    assert res2.status == "failed" and res2.summary is None
    assert short_gw.calls == 2

    # Bad then good recovers on bounded retry
    recover_gw = _ScriptedGateway([
        ModuleSummaryLLMOutput(summary="short", sufficient_context=True),
        ModuleSummaryLLMOutput(
            summary="This module covers supervised and unsupervised learning, classification, regression, and model evaluation.",
            sufficient_context=True,
        ),
    ])
    res3, _ = _run(
        ModuleSummaryAgent(recover_gw).summarize(  # type: ignore[arg-type]
            ModuleSummaryInput(module_id="m7", module_title="ML", module_content="Supervised and unsupervised learning fundamentals."),
        )
    )
    assert res3.status == "success"
    assert "supervised" in (res3.summary or "").lower()
    assert recover_gw.calls == 2


def test_llm_exception_and_workflow_rag_failure_handled_gracefully():
    err_gw = _ScriptedGateway([TimeoutError("Upstream timeout"), TimeoutError("Upstream timeout")])
    res, _ = _run(
        ModuleSummaryAgent(err_gw).summarize(  # type: ignore[arg-type]
            ModuleSummaryInput(module_id="m8", module_title="ML", module_content="Supervised and unsupervised learning fundamentals."),
        )
    )
    assert res.status == "failed"
    assert res.summary is None

    class _BrokenRag:
        async def retrieve_grounded(self, **_kwargs):
            raise RuntimeError("Vector store unreachable")

    state = _run(
        run_module_summary(
            ModuleSummaryInput(
                module_id="m9",
                module_title="Neural Networks",
                module_content="Covers perceptrons, activation functions, loss functions, and backpropagation.",
            ),
            gateway=MockInferenceGateway(),
            rag_client=_BrokenRag(),  # type: ignore[arg-type]
        )
    )
    assert state["status"] == "success"
    assert state["result"].source == "module_only"


def test_boundary_long_content():
    long_text = "Machine learning covers regression, classification, clustering, and evaluation. " * 200
    res, _ = _run(
        ModuleSummaryAgent(MockInferenceGateway()).summarize(
            ModuleSummaryInput(module_id="m-long", module_title="Comprehensive ML", module_content=long_text),
        )
    )
    assert res.status == "success"
    assert res.summary is not None


def test_api_summarize_chapter_preserves_existing_summary_and_enforces_rbac(client, teacher_h, student_h, monkeypatch):
    subj = client.post("/api/v1/subjects", json={"name": "AI Summary Subject"}, headers=teacher_h).json()
    cur = client.post(
        "/api/v1/curricula",
        json={
            "subject_id": subj["id"],
            "title": "ML Curriculum",
            "chapters": [
                {
                    "title": "Introduction to Machine Learning",
                    "summary": None,
                    "topics": [
                        {
                            "title": "Supervised Learning",
                            "description": "Classification and regression on labeled datasets.",
                            "difficulty": "beginner",
                            "outcomes": ["Differentiate classification and regression tasks."],
                        }
                    ],
                }
            ],
        },
        headers=teacher_h,
    ).json()
    ch_id = cur["chapters"][0]["id"]

    # Student cannot summarize
    assert client.post(f"/api/v1/curricula/{cur['id']}/chapters/{ch_id}/summarize", json={}, headers=student_h).status_code == 403

    # First generation succeeds and persists summary
    r1 = client.post(f"/api/v1/curricula/{cur['id']}/chapters/{ch_id}/summarize", json={}, headers=teacher_h)
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["status"] == "success" and d1["summary"]

    # Subsequent call without force preserves existing summary without invoking LLM
    import app.api.v1.curricula as curricula_api

    monkeypatch.setattr(curricula_api, "get_gateway", lambda: pytest.fail("Should not call LLM when summary already exists"))
    r2 = client.post(f"/api/v1/curricula/{cur['id']}/chapters/{ch_id}/summarize", json={"force": False}, headers=teacher_h)
    assert r2.status_code == 200 and r2.json()["summary"] == d1["summary"]

    # Forced regeneration failure preserves the previously saved summary
    monkeypatch.setattr(
        curricula_api,
        "get_gateway",
        lambda: _ScriptedGateway([RuntimeError("LLM outage"), RuntimeError("LLM outage")]),
    )
    r3 = client.post(f"/api/v1/curricula/{cur['id']}/chapters/{ch_id}/summarize", json={"force": True}, headers=teacher_h)
    assert r3.status_code == 200 and r3.json()["status"] == "failed"

    fetched = client.get(f"/api/v1/curricula/{cur['id']}", headers=teacher_h).json()
    assert fetched["chapters"][0]["summary"] == d1["summary"]
