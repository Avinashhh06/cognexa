"""Pure-Python in-memory VectorStore test double for RAG unit/integration tests."""
from __future__ import annotations

import math
import re
from typing import Any, Sequence

from ..config import EmbeddingConfig
from ..errors import IndexConfigError
from ..models import ChildChunk, EmbeddingRecord, ParentChunk


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _need_tenant(tenant_id: str) -> None:
    if not tenant_id or not isinstance(tenant_id, str):
        raise ValueError("tenant_id is required for every index operation")


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


def _matches(
    payload: dict[str, Any],
    *,
    tenant_id: str,
    document_ids: Sequence[str] | None = None,
    subject: str | None = None,
    topic: str | None = None,
    version: int | None = None,
    not_version: int | None = None,
) -> bool:
    if payload.get("tenant_id") != tenant_id:
        return False
    if document_ids and payload.get("document_id") not in document_ids:
        return False
    if subject and payload.get("subject") != subject:
        return False
    if topic and payload.get("topic") != topic:
        return False
    if version is not None and payload.get("version") != version:
        return False
    if not_version is not None and payload.get("version") == not_version:
        return False
    return True


class InMemoryVectorStore:
    """Thread-safe-enough pure-Python test double implementing VectorStore."""

    def __init__(self, embedding: EmbeddingConfig, prefix: str = "cognexa") -> None:
        self.emb = embedding
        self.name = f"{prefix}_{_slug(embedding.model)}_{embedding.dimension}"
        self.parents_name = f"{self.name}_parents"
        self._children: dict[str, tuple[ChildChunk, list[float], dict[int, float]]] = {}
        self._parents: dict[str, ParentChunk] = {}
        self._initialized = False

    def ensure_collection(self) -> None:
        self._initialized = True

    def health(self) -> dict[str, Any]:
        if not self._initialized:
            return {"ok": False, "collection": self.name, "error": "Collection not initialized"}
        return {"ok": True, "collection": self.name, "points": len(self._children), "status": "memory"}

    def upsert_children(
        self,
        chunks: Sequence[ChildChunk],
        records: Sequence[EmbeddingRecord],
        sparse: Sequence[tuple[list[int], list[float]]],
        batch: int = 128,
    ) -> int:
        if not (len(chunks) == len(records) == len(sparse)):
            raise ValueError("chunks, embedding records and sparse vectors must align 1:1")
        for c, r, (si, sv) in zip(chunks, records, sparse):
            if r.chunk_id != c.chunk_id:
                raise ValueError(f"embedding record {r.chunk_id} does not match chunk {c.chunk_id}")
            if r.model != self.emb.model or r.dimension != self.emb.dimension or len(r.vector) != self.emb.dimension:
                raise IndexConfigError(
                    f"Embedding ({r.model}, {r.dimension}) incompatible with collection ({self.emb.model}, {self.emb.dimension})"
                )
            _need_tenant(c.tenant_id)
            self._children[c.chunk_id] = (c, list(r.vector), dict(zip(si, sv)))
        return len(chunks)

    def upsert_parents(self, parents: Sequence[ParentChunk], batch: int = 64) -> int:
        for p in parents:
            _need_tenant(p.tenant_id)
            self._parents[p.chunk_id] = p
        return len(parents)

    def delete_document(
        self,
        tenant_id: str,
        document_id: str,
        keep_version: int | None = None,
        only_version: int | None = None,
    ) -> None:
        _need_tenant(tenant_id)
        for cid in [
            k
            for k, (c, _, _) in self._children.items()
            if _matches(
                c.model_dump(mode="json"),
                tenant_id=tenant_id,
                document_ids=[document_id],
                version=only_version,
                not_version=keep_version,
            )
        ]:
            del self._children[cid]
        for pid in [
            k
            for k, p in self._parents.items()
            if _matches(
                p.model_dump(mode="json"),
                tenant_id=tenant_id,
                document_ids=[document_id],
                version=only_version,
                not_version=keep_version,
            )
        ]:
            del self._parents[pid]

    def search_dense(
        self, vector: Sequence[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]:
        _need_tenant(tenant_id)
        if len(vector) != self.emb.dimension:
            raise IndexConfigError(f"Query vector dim {len(vector)} != {self.emb.dimension}")
        scored: list[tuple[ChildChunk, float]] = []
        for c, vec, _ in self._children.values():
            if _matches(c.model_dump(mode="json"), tenant_id=tenant_id, **flt):
                scored.append((c, _cosine(vector, vec)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:limit]

    def search_sparse(
        self, indices: list[int], values: list[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]:
        _need_tenant(tenant_id)
        if not indices:
            return []
        qmap = dict(zip(indices, values))
        scored: list[tuple[ChildChunk, float]] = []
        for c, _, sp in self._children.values():
            if _matches(c.model_dump(mode="json"), tenant_id=tenant_id, **flt):
                score = sum(w * sp.get(idx, 0.0) for idx, w in qmap.items())
                if score > 0:
                    scored.append((c, float(score)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:limit]

    def fetch_dense(self, chunk_ids: Sequence[str], tenant_id: str) -> dict[str, list[float]]:
        _need_tenant(tenant_id)
        out: dict[str, list[float]] = {}
        for cid in chunk_ids:
            row = self._children.get(cid)
            if row and row[0].tenant_id == tenant_id:
                out[cid] = list(row[1])
        return out

    def get_parents(self, parent_ids: Sequence[str], tenant_id: str) -> dict[str, ParentChunk]:
        _need_tenant(tenant_id)
        out: dict[str, ParentChunk] = {}
        for pid in dict.fromkeys(parent_ids):
            p = self._parents.get(pid)
            if p and p.tenant_id == tenant_id:
                out[pid] = p
        return out

    def count(self, tenant_id: str, document_id: str | None = None) -> int:
        _need_tenant(tenant_id)
        doc_ids = [document_id] if document_id else None
        return sum(
            1
            for c, _, _ in self._children.values()
            if _matches(c.model_dump(mode="json"), tenant_id=tenant_id, document_ids=doc_ids)
        )
