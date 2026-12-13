"""Zilliz Cloud / Milvus retrieval index adapter implementing VectorStore.

Layout
  <prefix>_<model>_<dim>           children: dense (FLOAT_VECTOR, COSINE) + sparse (SPARSE_FLOAT_VECTOR, IP)
  <prefix>_<model>_<dim>_parents   parents: 2-dim dummy FLOAT_VECTOR (Milvus requires dim >= 2) + ParentChunk payload
Notes:
- Milvus collection names only permit [A-Za-z0-9_], so model names are normalized with underscores.
- Sparse retrieval uses inner product (IP) over SparseEncoder weights when sparse_strategy='hashed_ip'.
  Unlike Qdrant's Modifier.IDF, Milvus SPARSE_INVERTED_INDEX does not apply server-side IDF to pre-hashed vectors.
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal, Sequence

from ..config import EmbeddingConfig
from ..errors import IndexConfigError
from ..models import ChildChunk, EmbeddingRecord, ParentChunk

DENSE, SPARSE = "dense", "sparse"
_PARENTS_DUMMY_VEC = [1.0, 0.0]
_MAX_ID_BYTES = 128
_MAX_META_BYTES = 256
_MAX_CONTENT_TYPE_BYTES = 64
_MAX_PAYLOAD_BYTES = 65535


def _validate_utf8_len(field: str, value: str, max_bytes: int) -> None:
    size = len(value.encode("utf-8"))
    if size > max_bytes:
        raise IndexConfigError(f"Field '{field}' exceeds Milvus limit ({size} > {max_bytes} UTF-8 bytes)")


def _milvus_slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", s.lower()).strip("_")


def _need_tenant(tenant_id: str) -> None:
    if not tenant_id or not isinstance(tenant_id, str):
        raise ValueError("tenant_id is required for every index operation")


def _escape(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"')


def _build_filter(
    tenant_id: str,
    document_ids: Sequence[str] | None = None,
    subject: str | None = None,
    topic: str | None = None,
    version: int | None = None,
    not_version: int | None = None,
) -> str:
    _need_tenant(tenant_id)
    clauses = [f'tenant_id == "{_escape(tenant_id)}"']
    if document_ids:
        vals = ", ".join(f'"{_escape(d)}"' for d in document_ids)
        clauses.append(f"document_id in [{vals}]")
    if subject:
        clauses.append(f'subject == "{_escape(subject)}"')
    if topic:
        clauses.append(f'topic == "{_escape(topic)}"')
    if version is not None:
        clauses.append(f"version == {int(version)}")
    if not_version is not None:
        clauses.append(f"version != {int(not_version)}")
    return " and ".join(clauses)


def _import_pymilvus():
    try:
        from pymilvus import DataType, MilvusClient  # type: ignore[import-not-found]
        return MilvusClient, DataType
    except ImportError as exc:  # pragma: no cover - exercised only when pymilvus is absent
        raise IndexConfigError(
            "pymilvus is required for MilvusIndex. Install 'pymilvus>=2.4.0' or use VECTOR_STORE_BACKEND=qdrant."
        ) from exc


def create_milvus_client(*, uri: str, token: str = "") -> Any:
    if not uri:
        raise IndexConfigError("MILVUS_URI must be set when VECTOR_STORE_BACKEND=milvus.")
    MilvusClient, _ = _import_pymilvus()
    kwargs: dict[str, Any] = {"uri": uri}
    if token:
        kwargs["token"] = token
    return MilvusClient(**kwargs)


class MilvusIndex:
    """Milvus / Zilliz Cloud adapter matching the QdrantIndex / VectorStore interface."""

    def __init__(
        self,
        client: Any,
        embedding: EmbeddingConfig,
        prefix: str = "cognexa",
        *,
        sparse_strategy: Literal["hashed_ip", "none"] = "hashed_ip",
    ) -> None:
        self.client = client
        self.emb = embedding
        self.sparse_strategy = sparse_strategy
        self.name = f"{_milvus_slug(prefix)}_{_milvus_slug(embedding.model)}_{embedding.dimension}"
        self.parents_name = f"{self.name}_parents"

    # ---- collection lifecycle ----
    def ensure_collection(self) -> None:
        _, DataType = _import_pymilvus()

        if not self.client.has_collection(self.name):
            schema = self.client.create_schema(auto_id=False, enable_dynamic_field=False)
            schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=64)
            schema.add_field(DENSE, DataType.FLOAT_VECTOR, dim=self.emb.dimension)
            if self.sparse_strategy != "none":
                schema.add_field(SPARSE, DataType.SPARSE_FLOAT_VECTOR, nullable=True)
            schema.add_field("tenant_id", DataType.VARCHAR, max_length=_MAX_ID_BYTES)
            schema.add_field("document_id", DataType.VARCHAR, max_length=_MAX_ID_BYTES)
            schema.add_field("subject", DataType.VARCHAR, max_length=_MAX_META_BYTES)
            schema.add_field("topic", DataType.VARCHAR, max_length=_MAX_META_BYTES)
            schema.add_field("content_type", DataType.VARCHAR, max_length=_MAX_CONTENT_TYPE_BYTES)
            schema.add_field("version", DataType.INT64)
            schema.add_field("payload", DataType.JSON)

            index_params = self.client.prepare_index_params()
            index_params.add_index(field_name=DENSE, index_type="AUTOINDEX", metric_type="COSINE")
            if self.sparse_strategy != "none":
                index_params.add_index(field_name=SPARSE, index_type="SPARSE_INVERTED_INDEX", metric_type="IP")
            self.client.create_collection(collection_name=self.name, schema=schema, index_params=index_params)

        if not self.client.has_collection(self.parents_name):
            pschema = self.client.create_schema(auto_id=False, enable_dynamic_field=False)
            pschema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=64)
            pschema.add_field("dummy_vec", DataType.FLOAT_VECTOR, dim=2)
            pschema.add_field("tenant_id", DataType.VARCHAR, max_length=_MAX_ID_BYTES)
            pschema.add_field("document_id", DataType.VARCHAR, max_length=_MAX_ID_BYTES)
            pschema.add_field("version", DataType.INT64)
            pschema.add_field("payload", DataType.JSON)

            pindex = self.client.prepare_index_params()
            pindex.add_index(field_name="dummy_vec", index_type="AUTOINDEX", metric_type="IP")
            self.client.create_collection(collection_name=self.parents_name, schema=pschema, index_params=pindex)

        self._validate()
        for coll in (self.name, self.parents_name):
            state_info = self.client.get_load_state(collection_name=coll)
            state_obj = (state_info or {}).get("state")
            state_name = getattr(state_obj, "name", str(state_obj or "")).lower()
            if state_name != "loaded":
                self.client.load_collection(collection_name=coll)

    def _validate(self) -> None:
        info = self.client.describe_collection(self.name)
        fields = {f["name"]: f for f in info.get("fields", [])}
        if DENSE not in fields:
            raise IndexConfigError(f"Collection '{self.name}' has no dense vector field '{DENSE}'")
        dim = (fields[DENSE].get("params") or {}).get("dim")
        if dim != self.emb.dimension:
            raise IndexConfigError(
                f"Collection '{self.name}' dimension {dim} != configured {self.emb.dimension}; "
                "reindex into a new collection (explicit migration)"
            )
        if self.sparse_strategy != "none" and SPARSE not in fields:
            raise IndexConfigError(f"Collection '{self.name}' has no sparse vector field '{SPARSE}'")

    def health(self) -> dict[str, Any]:
        try:
            self._validate()
            return {"ok": True, "collection": self.name, "points": self._raw_count(), "status": "milvus"}
        except Exception as exc:
            return {"ok": False, "collection": self.name, "error": f"{type(exc).__name__}: {exc}"}

    def _raw_count(self, flt: str | None = None) -> int:
        res = self.client.query(collection_name=self.name, filter=flt or "version >= 0", output_fields=["count(*)"])
        if res and isinstance(res[0], dict):
            return int(res[0].get("count(*)", 0))
        return 0

    # ---- writes ----
    def upsert_children(
        self,
        chunks: Sequence[ChildChunk],
        records: Sequence[EmbeddingRecord],
        sparse: Sequence[tuple[list[int], list[float]]],
        batch: int = 128,
    ) -> int:
        if not (len(chunks) == len(records) == len(sparse)):
            raise ValueError("chunks, embedding records and sparse vectors must align 1:1")
        rows: list[dict[str, Any]] = []
        for c, r, (si, sv) in zip(chunks, records, sparse):
            if r.chunk_id != c.chunk_id:
                raise ValueError(f"embedding record {r.chunk_id} does not match chunk {c.chunk_id}")
            if r.model != self.emb.model or r.dimension != self.emb.dimension or len(r.vector) != self.emb.dimension:
                raise IndexConfigError(
                    f"Embedding ({r.model}, {r.dimension}) incompatible with collection ({self.emb.model}, {self.emb.dimension})"
                )
            _need_tenant(c.tenant_id)
            subject = c.subject or ""
            topic = c.topic or ""
            _validate_utf8_len("tenant_id", c.tenant_id, _MAX_ID_BYTES)
            _validate_utf8_len("document_id", c.document_id, _MAX_ID_BYTES)
            _validate_utf8_len("subject", subject, _MAX_META_BYTES)
            _validate_utf8_len("topic", topic, _MAX_META_BYTES)
            _validate_utf8_len("content_type", c.content_type, _MAX_CONTENT_TYPE_BYTES)
            payload_json = c.model_dump_json()
            _validate_utf8_len("payload", payload_json, _MAX_PAYLOAD_BYTES)
            row: dict[str, Any] = {
                "id": c.chunk_id,
                DENSE: list(r.vector),
                "tenant_id": c.tenant_id,
                "document_id": c.document_id,
                "subject": subject,
                "topic": topic,
                "content_type": c.content_type,
                "version": int(c.version),
                "payload": c.model_dump(mode="json"),
            }
            if self.sparse_strategy != "none":
                row[SPARSE] = {int(idx): float(val) for idx, val in zip(si, sv)} if si else None
            rows.append(row)
        for i in range(0, len(rows), batch):
            self.client.upsert(collection_name=self.name, data=rows[i : i + batch])
        return len(rows)

    def upsert_parents(self, parents: Sequence[ParentChunk], batch: int = 64) -> int:
        rows: list[dict[str, Any]] = []
        for p in parents:
            _need_tenant(p.tenant_id)
            _validate_utf8_len("tenant_id", p.tenant_id, _MAX_ID_BYTES)
            _validate_utf8_len("document_id", p.document_id, _MAX_ID_BYTES)
            _validate_utf8_len("payload", p.model_dump_json(), _MAX_PAYLOAD_BYTES)
            rows.append(
                {
                    "id": p.chunk_id,
                    "dummy_vec": list(_PARENTS_DUMMY_VEC),
                    "tenant_id": p.tenant_id,
                    "document_id": p.document_id,
                    "version": int(p.version),
                    "payload": p.model_dump(mode="json"),
                }
            )
        for i in range(0, len(rows), batch):
            self.client.upsert(collection_name=self.parents_name, data=rows[i : i + batch])
        return len(rows)

    def delete_document(
        self,
        tenant_id: str,
        document_id: str,
        keep_version: int | None = None,
        only_version: int | None = None,
    ) -> None:
        flt = _build_filter(tenant_id, [document_id], version=only_version, not_version=keep_version)
        for coll in (self.name, self.parents_name):
            self.client.delete(collection_name=coll, filter=flt)

    # ---- reads ----
    def _search(
        self, anns_field: str, query_vec: Any, metric_type: str, tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]:
        flt_expr = _build_filter(tenant_id, **flt)
        hits = self.client.search(
            collection_name=self.name,
            data=[query_vec],
            anns_field=anns_field,
            filter=flt_expr,
            limit=limit,
            search_params={"metric_type": metric_type},
            output_fields=["payload"],
        )
        batch_hits = hits[0] if hits else []
        out: list[tuple[ChildChunk, float]] = []
        for hit in batch_hits:
            entity = hit.get("entity", hit)
            raw_payload = entity.get("payload") if isinstance(entity, dict) else None
            if raw_payload is None:
                continue
            chunk = ChildChunk.model_validate(json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload)
            score = float(hit.get("distance", hit.get("score", 0.0)))
            out.append((chunk, score))
        return out

    def search_dense(
        self, vector: Sequence[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]:
        if len(vector) != self.emb.dimension:
            raise IndexConfigError(f"Query vector dim {len(vector)} != {self.emb.dimension}")
        return self._search(DENSE, list(vector), "COSINE", tenant_id, limit, **flt)

    def search_sparse(
        self, indices: list[int], values: list[float], tenant_id: str, limit: int, **flt: Any
    ) -> list[tuple[ChildChunk, float]]:
        _need_tenant(tenant_id)
        if self.sparse_strategy == "none" or not indices:
            return []
        sparse_q = {int(idx): float(val) for idx, val in zip(indices, values)}
        return self._search(SPARSE, sparse_q, "IP", tenant_id, limit, **flt)

    def fetch_dense(self, chunk_ids: Sequence[str], tenant_id: str) -> dict[str, list[float]]:
        _need_tenant(tenant_id)
        if not chunk_ids:
            return {}
        rows = self.client.get(
            collection_name=self.name,
            ids=list(chunk_ids),
            output_fields=["id", "tenant_id", DENSE],
        )
        out: dict[str, list[float]] = {}
        for r in rows:
            if r.get("tenant_id") == tenant_id and DENSE in r:
                out[str(r["id"])] = list(r[DENSE])
        return out

    def get_parents(self, parent_ids: Sequence[str], tenant_id: str) -> dict[str, ParentChunk]:
        _need_tenant(tenant_id)
        ids = list(dict.fromkeys(parent_ids))
        if not ids:
            return {}
        rows = self.client.get(
            collection_name=self.parents_name,
            ids=ids,
            output_fields=["id", "tenant_id", "payload"],
        )
        out: dict[str, ParentChunk] = {}
        for r in rows:
            if r.get("tenant_id") != tenant_id:
                continue
            raw_payload = r.get("payload")
            if raw_payload is None:
                continue
            parent = ParentChunk.model_validate(json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload)
            out[str(r["id"])] = parent
        return out

    def count(self, tenant_id: str, document_id: str | None = None) -> int:
        flt = _build_filter(tenant_id, [document_id] if document_id else None)
        return self._raw_count(flt)
