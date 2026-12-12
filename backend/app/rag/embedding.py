"""Provider-independent embedding engine.

Uses the shared InferenceGateway (Account 1) via the PROPOSED Protocol in interfaces.py.
Features: batching (count + token budget), exponential backoff w/ jitter, timeout, empty-text
validation, dimension validation, content-hash cache hook, usage tracking, bounded concurrency.
A collection is bound to ONE (model, dimension); mixing is refused.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from typing import Protocol, Sequence

from .config import EmbeddingConfig
from .errors import EmbeddingDimensionError, EmbeddingError
from .interfaces import InferenceGateway
from .models import ChildChunk, EmbeddingRecord
from .tokens import TokenCounter, count_tokens

log = logging.getLogger("cognexa.rag.embedding")


class EmbeddingCache(Protocol):
    def get(self, key: str) -> list[float] | None: ...
    def set(self, key: str, vector: list[float]) -> None: ...


class InMemoryEmbeddingCache:
    def __init__(self) -> None:
        self._d: dict[str, list[float]] = {}

    def get(self, key: str) -> list[float] | None:
        return self._d.get(key)

    def set(self, key: str, vector: list[float]) -> None:
        self._d[key] = vector


def embed_text_for(chunk: ChildChunk) -> str:
    """Heading context improves embedding quality; stored content stays raw."""
    prefix = chunk.metadata.get("context_prefix", "")
    return f"{prefix}\n\n{chunk.content}" if prefix else chunk.content


def text_hash(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\x00{text}".encode()).hexdigest()


class EmbeddingEngine:
    def __init__(self, gateway: InferenceGateway, config: EmbeddingConfig | None = None,
                 cache: EmbeddingCache | None = None, token_counter: TokenCounter = count_tokens) -> None:
        self.gw, self.cfg, self.cache, self.tc = gateway, config or EmbeddingConfig(), cache, token_counter
        self.prompt_tokens = 0  # cumulative usage when the gateway reports it
        self._sem = asyncio.Semaphore(self.cfg.concurrency)

    def _batches(self, idx_texts: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
        out, cur, cur_t = [], [], 0
        for it in idx_texts:
            t = self.tc(it[1])
            if cur and (len(cur) >= self.cfg.batch_size or cur_t + t > self.cfg.max_tokens_per_batch):
                out.append(cur); cur, cur_t = [], 0
            cur.append(it); cur_t += t
        if cur:
            out.append(cur)
        return out

    async def _call(self, texts: list[str]) -> list[list[float]]:
        delay = self.cfg.base_delay_s
        for attempt in range(self.cfg.max_retries + 1):
            try:
                async with self._sem:
                    resp = await asyncio.wait_for(self.gw.embed(texts, model=self.cfg.model), self.cfg.timeout_s)
                if resp.model and resp.model != self.cfg.model:
                    raise EmbeddingError(f"Gateway returned model '{resp.model}', expected '{self.cfg.model}'")
                if len(resp.vectors) != len(texts):
                    raise EmbeddingError(f"Gateway returned {len(resp.vectors)} vectors for {len(texts)} texts")
                for v in resp.vectors:
                    if len(v) != self.cfg.dimension:
                        raise EmbeddingDimensionError(f"Got dimension {len(v)}, expected {self.cfg.dimension}")
                self.prompt_tokens += resp.prompt_tokens or 0
                return resp.vectors
            except (EmbeddingError, ValueError):
                raise  # deterministic failures: do not retry
            except Exception as e:  # rate limits, timeouts, transient gateway errors
                if attempt >= self.cfg.max_retries:
                    raise EmbeddingError(f"Embedding failed after {attempt + 1} attempts: {type(e).__name__}: {e}") from e
                wait = min(self.cfg.max_delay_s, delay) * (0.5 + random.random() / 2)
                log.warning("embed retry %d/%d in %.2fs (%s)", attempt + 1, self.cfg.max_retries, wait, type(e).__name__)
                await asyncio.sleep(wait)
                delay *= 2
        raise EmbeddingError("unreachable")

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        for i, t in enumerate(texts):
            if not t or not t.strip():
                raise EmbeddingError(f"Empty text at index {i}; refusing to embed")
        result: list[list[float] | None] = [None] * len(texts)
        todo: list[tuple[int, str]] = []
        for i, t in enumerate(texts):
            hit = self.cache.get(text_hash(self.cfg.model, t)) if self.cache else None
            if hit is not None:
                result[i] = hit
            else:
                todo.append((i, t))

        async def run(batch: list[tuple[int, str]]) -> None:
            vecs = await self._call([t for _, t in batch])
            for (i, t), v in zip(batch, vecs):
                result[i] = v
                if self.cache:
                    self.cache.set(text_hash(self.cfg.model, t), v)

        await asyncio.gather(*(run(b) for b in self._batches(todo)))
        return result  # type: ignore[return-value]

    async def embed_chunks(self, chunks: Sequence[ChildChunk]) -> list[EmbeddingRecord]:
        texts = [embed_text_for(c) for c in chunks]
        vecs = await self.embed_texts(texts)
        return [EmbeddingRecord(chunk_id=c.chunk_id, model=self.cfg.model, dimension=self.cfg.dimension,
                                vector=v, content_hash=text_hash(self.cfg.model, t))
                for c, t, v in zip(chunks, texts, vecs)]
