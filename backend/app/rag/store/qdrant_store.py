"""Qdrant retrieval index. PostgreSQL stays the source of truth; this is a rebuildable index.

Layout
  <prefix>_<model>_<dim>           children: named vectors "dense" (cosine) + "sparse" (IDF); payload = ChildChunk
  <prefix>_<model>_<dim>_parents   parents: payload-only (1-dim dummy vector). PROPOSED storage; Account 1 may
                                   move parents to PostgreSQL by providing another ParentStore.
Collection name embeds model+dimension so embeddings from different models can never share a collection.
EVERY read/write requires tenant_id. Point id == chunk_id (deterministic UUID) -> upserts are idempotent.
"""
from __future__ import annotations

import re
import warnings
from typing import Any, Sequence

from qdrant_client import QdrantClient, models

from ..config import EmbeddingConfig
from ..errors import IndexConfigError
from ..models import ChildChunk, EmbeddingRecord, ParentChunk

DENSE, SPARSE = "dense", "sparse"
_KEYWORD = ["tenant_id", "document_id", "subject", "topic", "content_type"]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _need_tenant(tenant_id: str) -> None:
    if not tenant_id or not isinstance(tenant_id, str):
        raise ValueError("tenant_id is required for every index operation")


def _flt(tenant_id: str, document_ids: Sequence[str] | None = None, subject: str | None = None, topic: str | None = None,
         version: int | None = None, not_version: int | None = None) -> models.Filter:
    _need_tenant(tenant_id)
    must: list[Any] = [models.FieldCondition(key="tenant_id", match=models.MatchValue(value=tenant_id))]
    if document_ids:
        must.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=list(document_ids))))
    if subject:
        must.append(models.FieldCondition(key="subject", match=models.MatchValue(value=subject)))
    if topic:
        must.append(models.FieldCondition(key="topic", match=models.MatchValue(value=topic)))
    if version is not None:
        must.append(models.FieldCondition(key="version", match=models.MatchValue(value=version)))
    must_not = [models.FieldCondition(key="version", match=models.MatchValue(value=not_version))] if not_version is not None else None
    return models.Filter(must=must, must_not=must_not)


class QdrantIndex:
    def __init__(self, client: QdrantClient, embedding: EmbeddingConfig, prefix: str = "cognexa") -> None:
        self.client, self.emb = client, embedding
        self.name = f"{prefix}_{_slug(embedding.model)}_{embedding.dimension}"
        self.parents_name = f"{self.name}_parents"

    # ---- collection lifecycle ----
    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.name):
            self.client.create_collection(
                self.name,
                vectors_config={DENSE: models.VectorParams(size=self.emb.dimension, distance=models.Distance.COSINE)},
                sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)})
        if not self.client.collection_exists(self.parents_name):
            self.client.create_collection(self.parents_name, vectors_config=models.VectorParams(size=1, distance=models.Distance.DOT))
        self._validate()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # local mode ignores payload indexes; server honours them
            for coll in (self.name, self.parents_name):
                for f in (["tenant_id", "document_id"] if coll == self.parents_name else _KEYWORD):
                    self.client.create_payload_index(coll, f, models.PayloadSchemaType.KEYWORD)
                self.client.create_payload_index(coll, "version", models.PayloadSchemaType.INTEGER)

    def _validate(self) -> None:
        info = self.client.get_collection(self.name)
        vec = info.config.params.vectors
        if not isinstance(vec, dict) or DENSE not in vec:
            raise IndexConfigError(f"Collection '{self.name}' has no named dense vector '{DENSE}'")
        if vec[DENSE].size != self.emb.dimension:
            raise IndexConfigError(f"Collection '{self.name}' dimension {vec[DENSE].size} != configured {self.emb.dimension}; "
                                   "reindex into a new collection (explicit migration)")
        if vec[DENSE].distance != models.Distance.COSINE:
            raise IndexConfigError(f"Collection '{self.name}' distance is {vec[DENSE].distance}, expected cosine")
        if not info.config.params.sparse_vectors or SPARSE not in info.config.params.sparse_vectors:
            raise IndexConfigError(f"Collection '{self.name}' has no sparse vector '{SPARSE}'")

    def health(self) -> dict[str, Any]:
        try:
            self._validate()
            info = self.client.get_collection(self.name)
            return {"ok": True, "collection": self.name, "points": self.client.count(self.name, exact=True).count,
                    "status": str(info.status)}
        except Exception as e:
            return {"ok": False, "collection": self.name, "error": f"{type(e).__name__}: {e}"}

    # ---- writes ----
    def upsert_children(self, chunks: Sequence[ChildChunk], records: Sequence[EmbeddingRecord],
                        sparse: Sequence[tuple[list[int], list[float]]], batch: int = 128) -> int:
        if not (len(chunks) == len(records) == len(sparse)):
            raise ValueError("chunks, embedding records and sparse vectors must align 1:1")
        pts = []
        for c, r, (si, sv) in zip(chunks, records, sparse):
            if r.chunk_id != c.chunk_id:
                raise ValueError(f"embedding record {r.chunk_id} does not match chunk {c.chunk_id}")
            if r.model != self.emb.model or r.dimension != self.emb.dimension or len(r.vector) != self.emb.dimension:
                raise IndexConfigError(f"Embedding ({r.model}, {r.dimension}) incompatible with collection ({self.emb.model}, {self.emb.dimension})")
            pts.append(models.PointStruct(id=c.chunk_id, vector={DENSE: r.vector, SPARSE: models.SparseVector(indices=si, values=sv)},
                                          payload=c.model_dump(mode="json")))
        for i in range(0, len(pts), batch):
            self.client.upsert(self.name, pts[i:i + batch], wait=True)
        return len(pts)

    def upsert_parents(self, parents: Sequence[ParentChunk], batch: int = 64) -> int:
        pts = [models.PointStruct(id=p.chunk_id, vector=[1.0], payload=p.model_dump(mode="json")) for p in parents]
        for i in range(0, len(pts), batch):
            self.client.upsert(self.parents_name, pts[i:i + batch], wait=True)
        return len(pts)

    def delete_document(self, tenant_id: str, document_id: str, keep_version: int | None = None, only_version: int | None = None) -> None:
        """Delete all vectors of a document (children + parents). keep_version removes STALE versions only."""
        f = _flt(tenant_id, [document_id], version=only_version, not_version=keep_version)
        for coll in (self.name, self.parents_name):
            self.client.delete(coll, points_selector=models.FilterSelector(filter=f), wait=True)

    # ---- reads ----
    def _search(self, using: str, query: Any, tenant_id: str, limit: int, **flt: Any) -> list[tuple[ChildChunk, float]]:
        res = self.client.query_points(self.name, query=query, using=using, query_filter=_flt(tenant_id, **flt),
                                       limit=limit, with_payload=True).points
        return [(ChildChunk.model_validate(p.payload), float(p.score)) for p in res]

    def search_dense(self, vector: Sequence[float], tenant_id: str, limit: int, **flt: Any) -> list[tuple[ChildChunk, float]]:
        if len(vector) != self.emb.dimension:
            raise IndexConfigError(f"Query vector dim {len(vector)} != {self.emb.dimension}")
        return self._search(DENSE, list(vector), tenant_id, limit, **flt)

    def search_sparse(self, indices: list[int], values: list[float], tenant_id: str, limit: int, **flt: Any) -> list[tuple[ChildChunk, float]]:
        if not indices:
            return []
        return self._search(SPARSE, models.SparseVector(indices=indices, values=values), tenant_id, limit, **flt)

    def fetch_dense(self, chunk_ids: Sequence[str], tenant_id: str) -> dict[str, list[float]]:
        _need_tenant(tenant_id)
        out = {}
        for p in self.client.retrieve(self.name, ids=list(chunk_ids), with_vectors=[DENSE], with_payload=["tenant_id"]):
            if (p.payload or {}).get("tenant_id") == tenant_id:
                out[str(p.id)] = list(p.vector[DENSE])  # type: ignore[index]
        return out

    def get_parents(self, parent_ids: Sequence[str], tenant_id: str) -> dict[str, ParentChunk]:
        _need_tenant(tenant_id)
        res = self.client.retrieve(self.parents_name, ids=list(dict.fromkeys(parent_ids)), with_payload=True)
        return {str(p.id): ParentChunk.model_validate(p.payload) for p in res if (p.payload or {}).get("tenant_id") == tenant_id}

    def count(self, tenant_id: str, document_id: str | None = None) -> int:
        f = _flt(tenant_id, [document_id] if document_id else None)
        return self.client.count(self.name, count_filter=f, exact=True).count
