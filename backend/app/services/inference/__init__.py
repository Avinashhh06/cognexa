"""Centralized LLM Inference Gateway factory."""
from __future__ import annotations

from app.config.settings import get_settings
from app.services.inference.gateway import InferenceGateway, Message, ToolSpec
from app.services.inference.mock_provider import MockInferenceGateway
from app.services.inference.openai_provider import OpenAIInferenceGateway


def get_gateway() -> InferenceGateway:
    """Return configured InferenceGateway (honours LLM_PROVIDER=openai|mock)."""
    s = get_settings()
    if s.llm_provider.lower() == "mock":
        return MockInferenceGateway(
            model_name=s.openai_generation_model,
            embedding_model=s.openai_embedding_model,
            embedding_dim=s.rag_embedding_dimension,
        )
    return OpenAIInferenceGateway(
        api_key=s.openai_api_key,
        base_url=s.openai_base_url,
        generation_model=s.openai_generation_model,
        embedding_model=s.openai_embedding_model,
        timeout_seconds=s.openai_timeout_seconds,
        max_retries=s.openai_max_retries,
    )


__all__ = [
    "InferenceGateway",
    "Message",
    "ToolSpec",
    "MockInferenceGateway",
    "OpenAIInferenceGateway",
    "get_gateway",
]
