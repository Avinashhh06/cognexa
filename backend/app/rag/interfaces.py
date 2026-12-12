"""PROPOSED interfaces to Account 1 components.

Account 1's real docs (INTEGRATION_CONTRACT.md etc.) were NOT available.
These Protocols are our minimal assumptions. Account 1 adapts the real gateway /
repositories to them; nothing in app/rag imports Account 1 code directly.
Status: PROPOSED — awaiting alignment.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from .models import IngestionResult


@dataclass
class EmbeddingResponse:
    vectors: list[list[float]]
    model: str
    prompt_tokens: int | None = None


class InferenceGateway(Protocol):
    """Shared OpenAI gateway (Account 1). We do NOT build a second one."""

    async def embed(self, texts: Sequence[str], *, model: str) -> EmbeddingResponse: ...


class DocumentRepository(Protocol):
    """PostgreSQL = source of truth for document records. Account 1 owns it."""

    async def get_ingestion_status(self, document_id: str, tenant_id: str) -> IngestionResult | None: ...

    async def save_ingestion_status(self, tenant_id: str, result: IngestionResult) -> None: ...
