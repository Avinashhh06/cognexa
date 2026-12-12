"""Adapters bridging the centralized InferenceGateway to Account 2 (RAG) and Account 3 (Agents)."""
from __future__ import annotations

from typing import Sequence, TypeVar

from pydantic import BaseModel

from app.rag.interfaces import EmbeddingResponse
from app.services.inference.gateway import InferenceGateway, Message

T = TypeVar("T", bound=BaseModel)


class RagInferenceAdapter:
    """Implements app.rag.interfaces.InferenceGateway using core InferenceGateway."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def embed(self, texts: Sequence[str], *, model: str) -> EmbeddingResponse:
        res = await self._gateway.aembed(texts, model=model)
        return EmbeddingResponse(
            vectors=res.vectors,
            model=res.model,
            prompt_tokens=res.prompt_tokens,
        )


class AgentLLMGatewayAdapter:
    """Implements app.agents.contracts.LLMGateway using core InferenceGateway."""

    def __init__(self, gateway: InferenceGateway) -> None:
        self._gateway = gateway

    async def generate_structured(
        self,
        *,
        prompt: str,
        response_model: type[T],
        timeout_s: float = 20.0,
    ) -> T:
        res = await self._gateway.agenerate_structured(
            [Message(role="user", content=prompt)],
            response_model,
            timeout_s=timeout_s,
        )
        return res.output
