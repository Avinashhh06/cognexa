"""Centralized Inference Gateway contracts and result types."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, Sequence, TypeVar, runtime_checkable

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class Message:
    role: str  # system | user | assistant | tool
    content: str
    name: str | None = None
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema


@dataclass(frozen=True)
class GenerationResult:
    output: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    request_id: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class StructuredResult[T: BaseModel]:
    output: T
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    request_id: str | None = None


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    model: str
    prompt_tokens: int = 0
    request_id: str | None = None


@runtime_checkable
class InferenceGateway(Protocol):
    """Unified sync + async inference gateway used by all agents and RAG."""

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult: ...

    async def agenerate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult: ...

    def generate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]: ...

    async def agenerate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]: ...

    def generate_with_tools(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        tool_executor: Callable[[str, dict[str, Any]], str],
        model: str | None = None,
        max_rounds: int = 4,
        timeout_s: float | None = None,
    ) -> GenerationResult: ...

    def embed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult: ...

    async def aembed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult: ...
