"""Agent 9: Module Summary Agent — grounded, concise educational summaries for curriculum modules."""
from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.adapters import sanitize_untrusted_text
from app.rag.citations import format_evidence_prompt
from app.rag.models import Citation, GroundedContext
from app.services.inference.gateway import InferenceGateway, Message

log = logging.getLogger("cognexa.agents.module_summary")

_MIN_MODULE_CONTENT_CHARS = 24
_MIN_MODULE_WORDS = 4


class ModuleSummaryInput(BaseModel):
    module_id: str
    module_title: str = Field(min_length=1, max_length=250)
    module_content: str = ""
    topics: list[str] = Field(default_factory=list)
    grade_level: str | None = None
    subject_name: str | None = None
    document_ids: list[str] | None = None


class ModuleSummaryLLMOutput(BaseModel):
    summary: str = Field(min_length=1, max_length=1500)
    sufficient_context: bool = True


class ModuleSummaryResult(BaseModel):
    module_id: str
    summary: str | None = None
    status: Literal["success", "insufficient_context", "failed"]
    source: Literal["module_and_rag", "module_only", "rag_only", "none"] = "none"
    citations: list[Citation] = Field(default_factory=list)
    reason: str | None = None


def _has_meaningful_module_content(req: ModuleSummaryInput) -> bool:
    combined = " ".join(p for p in [req.module_content.strip(), *req.topics] if p and p.strip()).strip()
    if not combined:
        return False
    # Strip the bare title if repeated, then verify substantive words remain.
    words = re.findall(r"\w+", combined)
    return len(combined) >= _MIN_MODULE_CONTENT_CHARS and len(words) >= _MIN_MODULE_WORDS


def _is_valid_summary_text(text: str) -> bool:
    cleaned = text.strip()
    if len(cleaned) < 20:
        return False
    if cleaned.startswith("{") or cleaned.startswith("["):
        return False
    words = re.findall(r"\w+", cleaned)
    return len(words) >= 5


class ModuleSummaryAgent:
    """Generates a 2-4 sentence grounded summary for a curriculum module (Chapter)."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def summarize(
        self,
        req: ModuleSummaryInput,
        *,
        context: GroundedContext | None = None,
        timeout_s: float = 25.0,
    ) -> tuple[ModuleSummaryResult, dict]:
        has_rag = bool(context is not None and context.sufficient_evidence and context.passages)
        has_module = _has_meaningful_module_content(req)

        if not has_rag and not has_module:
            return (
                ModuleSummaryResult(
                    module_id=req.module_id,
                    summary=None,
                    status="insufficient_context",
                    source="none",
                    citations=[],
                    reason="Not enough module content or verified document context to generate a reliable summary.",
                ),
                {"model": "deterministic_insufficient_context", "prompt_tokens": 0, "completion_tokens": 0},
            )

        if has_rag and has_module:
            source: Literal["module_and_rag", "module_only", "rag_only", "none"] = "module_and_rag"
        elif has_rag:
            source = "rag_only"
        else:
            source = "module_only"

        evidence_block = (
            sanitize_untrusted_text(format_evidence_prompt(context))
            if has_rag and context is not None
            else "No external document passages available."
        )
        topics_block = "\n".join(f"- {t}" for t in req.topics if t.strip()) or "None listed"
        module_body = sanitize_untrusted_text(req.module_content.strip()) if req.module_content.strip() else "None provided"

        prompt = (
            "You are COGNEXA Module Summary Agent.\n"
            "Write a concise, clear, learner-friendly summary of 2 to 4 sentences for the curriculum module below.\n"
            "Rules:\n"
            "1. Explain the central topic and highlight the most important concepts.\n"
            "2. Use ONLY the provided module details and verified document passages.\n"
            "3. NEVER invent topics, concepts, or facts not supported by the provided text.\n"
            "4. If the provided information is too sparse or vague to summarize reliably, set sufficient_context=false.\n\n"
            f"Subject: {req.subject_name or 'General'}\n"
            f"Learner Level: {req.grade_level or 'General'}\n"
            f"Module Title: {req.module_title}\n"
            f"Module Content:\n{module_body}\n"
            f"Topics:\n{topics_block}\n\n"
            f"Document Context:\n{evidence_block}"
        )
        messages = [
            Message(role="system", content="Output valid JSON matching ModuleSummaryLLMOutput. Be concise and strictly grounded."),
            Message(role="user", content=prompt),
        ]

        last_error: str | None = None
        usage: dict = {"model": "unknown", "prompt_tokens": 0, "completion_tokens": 0}
        for attempt in range(2):
            try:
                res = await self._gateway.agenerate_structured(
                    messages,
                    ModuleSummaryLLMOutput,
                    timeout_s=timeout_s,
                )
                usage = {
                    "model": res.model,
                    "prompt_tokens": res.prompt_tokens,
                    "completion_tokens": res.completion_tokens,
                    "request_id": res.request_id,
                }
                if not res.output.sufficient_context:
                    return (
                        ModuleSummaryResult(
                            module_id=req.module_id,
                            summary=None,
                            status="insufficient_context",
                            source=source,
                            citations=list(context.citations) if has_rag and context is not None else [],
                            reason="Available module and document context is insufficient for a reliable summary.",
                        ),
                        usage,
                    )
                cleaned = res.output.summary.strip()
                if not _is_valid_summary_text(cleaned):
                    last_error = "Generated summary failed quality validation (empty, too short, or malformed)."
                    log.warning("module_summary_validation_failed module_id=%s attempt=%d", req.module_id, attempt + 1)
                    continue
                return (
                    ModuleSummaryResult(
                        module_id=req.module_id,
                        summary=cleaned,
                        status="success",
                        source=source,
                        citations=list(context.citations) if has_rag and context is not None else [],
                    ),
                    usage,
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                log.warning("module_summary_llm_error module_id=%s attempt=%d err=%s", req.module_id, attempt + 1, type(exc).__name__)
                if attempt == 0:
                    continue

        return (
            ModuleSummaryResult(
                module_id=req.module_id,
                summary=None,
                status="failed",
                source=source,
                citations=[],
                reason=last_error or "Module summary generation failed.",
            ),
            usage,
        )
