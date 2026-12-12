"""OpenAI Inference Gateway with retries, exponential backoff, structured outputs, and tool calling."""
from __future__ import annotations

import asyncio
import json
import random
import time
from typing import Any, Callable, Sequence, TypeVar

import httpx
from pydantic import BaseModel

from app.core.errors import UpstreamError
from app.core.logging import get_logger
from app.services.inference.gateway import (
    EmbeddingResult,
    GenerationResult,
    Message,
    StructuredResult,
    ToolSpec,
)

T = TypeVar("T", bound=BaseModel)
log = get_logger(__name__)

_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


def _to_openai_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        item: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.name:
            item["name"] = m.name
        if m.tool_call_id:
            item["tool_call_id"] = m.tool_call_id
        out.append(item)
    return out


class OpenAIInferenceGateway:
    """Centralized OpenAI HTTP client with retry/backoff and error normalization."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        generation_model: str = "gpt-4.1-mini",
        embedding_model: str = "text-embedding-3-small",
        timeout_seconds: float = 60.0,
        max_retries: int = 4,
    ) -> None:
        if not api_key:
            raise UpstreamError("OPENAI_API_KEY is not configured.")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._generation_model = generation_model
        self._embedding_model = embedding_model
        self._timeout = timeout_seconds
        self._max_retries = max_retries

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _post_sync(self, path: str, payload: dict[str, Any], timeout_s: float | None = None) -> tuple[dict[str, Any], str | None]:
        url = f"{self._base_url}{path}"
        timeout = timeout_s or self._timeout
        last_err: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, headers=self._headers(), json=payload)
                if resp.status_code in _RETRYABLE_STATUS and attempt < self._max_retries - 1:
                    time.sleep(min(20.0, (2 ** attempt) + random.uniform(0, 0.4)))
                    continue
                if resp.status_code >= 400:
                    raise UpstreamError(f"OpenAI upstream error ({resp.status_code}).")
                return resp.json(), resp.headers.get("x-request-id")
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < self._max_retries - 1:
                    time.sleep(min(20.0, (2 ** attempt) + random.uniform(0, 0.4)))
                    continue
                raise UpstreamError(f"OpenAI transport/timeout error: {type(exc).__name__}") from exc
        raise UpstreamError(f"OpenAI request failed: {last_err}")

    async def _post_async(self, path: str, payload: dict[str, Any], timeout_s: float | None = None) -> tuple[dict[str, Any], str | None]:
        url = f"{self._base_url}{path}"
        timeout = timeout_s or self._timeout
        last_err: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    resp = await client.post(url, headers=self._headers(), json=payload)
                if resp.status_code in _RETRYABLE_STATUS and attempt < self._max_retries - 1:
                    await asyncio.sleep(min(20.0, (2 ** attempt) + random.uniform(0, 0.4)))
                    continue
                if resp.status_code >= 400:
                    raise UpstreamError(f"OpenAI upstream error ({resp.status_code}).")
                return resp.json(), resp.headers.get("x-request-id")
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < self._max_retries - 1:
                    await asyncio.sleep(min(20.0, (2 ** attempt) + random.uniform(0, 0.4)))
                    continue
                raise UpstreamError(f"OpenAI transport/timeout error: {type(exc).__name__}") from exc
        raise UpstreamError(f"OpenAI request failed: {last_err}")

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        used_model = model or self._generation_model
        data, req_id = self._post_sync(
            "/chat/completions",
            {"model": used_model, "messages": _to_openai_messages(messages), "temperature": temperature},
            timeout_s=timeout_s,
        )
        choice = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        return GenerationResult(
            output=choice.get("content") or "",
            model=data.get("model", used_model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            request_id=req_id,
        )

    async def agenerate(
        self,
        messages: Sequence[Message],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        used_model = model or self._generation_model
        data, req_id = await self._post_async(
            "/chat/completions",
            {"model": used_model, "messages": _to_openai_messages(messages), "temperature": temperature},
            timeout_s=timeout_s,
        )
        choice = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        return GenerationResult(
            output=choice.get("content") or "",
            model=data.get("model", used_model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            request_id=req_id,
        )

    def _structured_payload(self, messages: Sequence[Message], schema: type[T], model: str, temperature: float) -> dict[str, Any]:
        return {
            "model": model,
            "messages": _to_openai_messages(messages),
            "temperature": temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": False,
                    "schema": schema.model_json_schema(),
                },
            },
        }

    def generate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]:
        used_model = model or self._generation_model
        data, req_id = self._post_sync(
            "/chat/completions",
            self._structured_payload(messages, schema, used_model, temperature),
            timeout_s=timeout_s,
        )
        raw = data["choices"][0]["message"].get("content") or "{}"
        parsed = schema.model_validate_json(raw)
        usage = data.get("usage") or {}
        return StructuredResult(
            output=parsed,
            model=data.get("model", used_model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            request_id=req_id,
        )

    async def agenerate_structured(
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        timeout_s: float | None = None,
    ) -> StructuredResult[T]:
        used_model = model or self._generation_model
        data, req_id = await self._post_async(
            "/chat/completions",
            self._structured_payload(messages, schema, used_model, temperature),
            timeout_s=timeout_s,
        )
        raw = data["choices"][0]["message"].get("content") or "{}"
        parsed = schema.model_validate_json(raw)
        usage = data.get("usage") or {}
        return StructuredResult(
            output=parsed,
            model=data.get("model", used_model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            request_id=req_id,
        )

    def generate_with_tools(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSpec],
        *,
        tool_executor: Callable[[str, dict[str, Any]], str],
        model: str | None = None,
        max_rounds: int = 4,
        timeout_s: float | None = None,
    ) -> GenerationResult:
        used_model = model or self._generation_model
        convo = _to_openai_messages(messages)
        tool_defs = [
            {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
            for t in tools
        ]
        total_prompt = 0
        total_completion = 0
        req_id: str | None = None
        for _ in range(max_rounds):
            data, req_id = self._post_sync(
                "/chat/completions",
                {"model": used_model, "messages": convo, "tools": tool_defs},
                timeout_s=timeout_s,
            )
            usage = data.get("usage") or {}
            total_prompt += int(usage.get("prompt_tokens", 0))
            total_completion += int(usage.get("completion_tokens", 0))
            msg = data["choices"][0]["message"]
            tcalls = msg.get("tool_calls") or []
            if not tcalls:
                return GenerationResult(
                    output=msg.get("content") or "",
                    model=data.get("model", used_model),
                    prompt_tokens=total_prompt,
                    completion_tokens=total_completion,
                    request_id=req_id,
                )
            convo.append(msg)
            for tc in tcalls:
                fn = tc["function"]
                args = json.loads(fn.get("arguments") or "{}")
                result_str = tool_executor(fn["name"], args)
                convo.append({"role": "tool", "tool_call_id": tc["id"], "content": result_str})
        raise UpstreamError("Tool calling exceeded max_rounds without final response.")

    @staticmethod
    def _parse_embeddings(data: dict[str, Any], used_model: str, req_id: str | None) -> EmbeddingResult:
        raw_items = data.get("data")
        if not isinstance(raw_items, list):
            raise UpstreamError("Embedding response missing 'data' list.")
        indexed = sorted(
            enumerate(raw_items),
            key=lambda pair: pair[1]["index"] if isinstance(pair[1], dict) and isinstance(pair[1].get("index"), int) else pair[0],
        )
        vectors: list[list[float]] = []
        for _, item in indexed:
            if not isinstance(item, dict) or not isinstance(item.get("embedding"), list):
                raise UpstreamError("Embedding response item missing valid 'embedding' vector.")
            vectors.append(item["embedding"])
        usage = data.get("usage") or {}
        return EmbeddingResult(
            vectors=vectors,
            model=data.get("model", used_model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            request_id=req_id,
        )

    def embed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult:
        used_model = model or self._embedding_model
        data, req_id = self._post_sync(
            "/embeddings",
            {"model": used_model, "input": list(texts)},
            timeout_s=timeout_s,
        )
        return self._parse_embeddings(data, used_model, req_id)

    async def aembed(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
        timeout_s: float | None = None,
    ) -> EmbeddingResult:
        used_model = model or self._embedding_model
        data, req_id = await self._post_async(
            "/embeddings",
            {"model": used_model, "input": list(texts)},
            timeout_s=timeout_s,
        )
        return self._parse_embeddings(data, used_model, req_id)
