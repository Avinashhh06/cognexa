"""PROPOSED service interfaces this module needs from other accounts.

As of feature/agentic-ai@8348a93 no Account 1 (backend/DB/LLM gateway) or Account 2 (RAG) code exists in the repo,
so these are Protocols describing the *minimum* we depend on. Account 1/2 should implement or adapt to them; nothing
here claims those APIs already exist. Keeping them as Protocols means agents never import a vendor SDK or API key.
"""
from __future__ import annotations

from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

from app.adaptive_learning.schemas import LearnerSnapshot, MasteryEvidence

T = TypeVar("T", bound=BaseModel)


@runtime_checkable
class LLMGateway(Protocol):
    """Account 1's centralised inference gateway (auth, keys, rate limits, logging live there)."""
    async def generate_structured(self, *, prompt: str, response_model: type[T], timeout_s: float = 20.0) -> T: ...


@runtime_checkable
class AccessPolicy(Protocol):
    """Account 1's authorisation layer. Must answer from real roles/enrolment, never from request payload."""
    async def can_view_learner(self, requester_id: str, learner_id: str) -> bool: ...


@runtime_checkable
class LearnerSnapshotRepository(Protocol):
    """Returns the engagement snapshot normalised to the 0-100 definitions in schemas.LearnerSnapshot, or None."""
    async def get_snapshot(self, learner_id: str) -> LearnerSnapshot | None: ...


@runtime_checkable
class AssessmentEvidenceRepository(Protocol):
    """Graded attempts from COGNEXA's own assessment workflow. Must only return rows for `learner_id`."""
    async def list_evidence(self, learner_id: str, topic_ids: list[str] | None = None) -> list[MasteryEvidence]: ...


@runtime_checkable
class RAGClient(Protocol):
    """Account 2 retrieval contract (used by tutor / assignment workflows, NOT by the adaptive workflow below)."""
    async def retrieve(self, *, query: str, topic_ids: list[str], top_k: int = 5) -> list[dict]: ...
