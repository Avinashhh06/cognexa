import asyncio
import json
import sys
import types
from types import SimpleNamespace

import pytest

from qdrant_client import QdrantClient

from app.rag.config import ChunkingConfig, EmbeddingConfig, RagConfig, RetrievalConfig
from app.rag.errors import IndexConfigError
from app.rag.models import ChildChunk, DocumentMetadata, EmbeddingRecord, ParentChunk, RetrievalQuery
from app.rag.service import RagService
from app.rag.store import InMemoryVectorStore, MilvusIndex, QdrantIndex, VectorStore
from app.rag.store.milvus_store import _build_filter

from helpers import DIM, HashGateway

EMB = EmbeddingConfig(model="gemini-embedding-2", dimension=DIM, base_delay_s=0.001)
CFG = RagConfig(
    embedding=EMB,
    chunking=ChunkingConfig(parent_min_tokens=15, parent_max_tokens=60, child_max_tokens=25, child_overlap_tokens=3),
    retrieval=RetrievalConfig(top_k=5, rerank_top_n=3, context_token_budget=800),
)
BIO = b"# Photosynthesis\n\nChloroplasts capture sunlight and convert carbon dioxide and water into glucose and oxygen.\n"
PHY = b"# Motion\n\nNewton's second law states that force equals mass times acceleration.\n"


def run(c):
    return asyncio.run(c)


class _FakeSchema:
    def __init__(self):
        self.fields = []

    def add_field(self, name, dtype, **kwargs):
        self.fields.append({"name": name, "dtype": dtype, "params": dict(kwargs)})


class _FakeIndexParams:
    def __init__(self):
        self.indexes = []

    def add_index(self, **kwargs):
        self.indexes.append(kwargs)


class _FakeMilvusClient:
    def __init__(self, *, dim=DIM, include_sparse=True, load_state="Loaded"):
        self.collections: dict[str, dict] = {}
        self.rows: dict[str, dict[str, dict]] = {}
        self.calls: list[tuple[str, dict]] = []
        self._dim = dim
        self._include_sparse = include_sparse
        self.load_states: dict[str, str] = {}
        self._default_load_state = load_state

    def has_collection(self, name: str) -> bool:
        return name in self.collections

    def create_schema(self, **_kwargs):
        return _FakeSchema()

    def prepare_index_params(self):
        return _FakeIndexParams()

    def create_collection(self, *, collection_name: str, schema: _FakeSchema, index_params: _FakeIndexParams):
        self.collections[collection_name] = {"fields": schema.fields, "indexes": index_params.indexes}
        self.rows[collection_name] = {}
        self.load_states[collection_name] = "Loaded"

    def describe_collection(self, collection_name: str):
        return self.collections[collection_name]

    def get_load_state(self, *, collection_name: str):
        return {"state": self.load_states.get(collection_name, self._default_load_state)}

    def load_collection(self, *, collection_name: str):
        self.calls.append(("load_collection", {"collection_name": collection_name}))
        self.load_states[collection_name] = "Loaded"

    def upsert(self, *, collection_name: str, data: list[dict]):
        self.calls.append(("upsert", {"collection_name": collection_name, "count": len(data)}))
        for row in data:
            self.rows.setdefault(collection_name, {})[row["id"]] = row

    def delete(self, *, collection_name: str, filter: str):
        self.calls.append(("delete", {"collection_name": collection_name, "filter": filter}))

    def search(self, *, collection_name: str, data, anns_field: str, filter: str, limit: int, search_params: dict, output_fields: list[str]):
        self.calls.append(
            (
                "search",
                {
                    "collection_name": collection_name,
                    "anns_field": anns_field,
                    "filter": filter,
                    "limit": limit,
                    "metric_type": search_params.get("metric_type"),
                },
            )
        )
        rows = list(self.rows.get(collection_name, {}).values())[:limit]
        return [[{"id": r["id"], "distance": 0.91, "entity": {"payload": r["payload"]}} for r in rows]]

    def get(self, *, collection_name: str, ids: list[str], output_fields: list[str]):
        self.calls.append(("get", {"collection_name": collection_name, "ids": ids}))
        coll = self.rows.get(collection_name, {})
        return [coll[i] for i in ids if i in coll]

    def query(self, *, collection_name: str, filter: str, output_fields: list[str]):
        assert filter != "", "Milvus query() must not receive an empty filter string"
        self.calls.append(("query", {"collection_name": collection_name, "filter": filter}))
        return [{"count(*)": len(self.rows.get(collection_name, {}))}]


def _install_fake_pymilvus(monkeypatch):
    fake_mod = types.ModuleType("pymilvus")
    fake_mod.DataType = SimpleNamespace(
        VARCHAR="VARCHAR",
        FLOAT_VECTOR="FLOAT_VECTOR",
        SPARSE_FLOAT_VECTOR="SPARSE_FLOAT_VECTOR",
        INT64="INT64",
        JSON="JSON",
    )
    fake_mod.MilvusClient = _FakeMilvusClient
    monkeypatch.setitem(sys.modules, "pymilvus", fake_mod)


def test_vector_store_protocol_conformance(monkeypatch):
    _install_fake_pymilvus(monkeypatch)
    assert isinstance(InMemoryVectorStore(EMB), VectorStore)
    assert isinstance(MilvusIndex(_FakeMilvusClient(), EMB), VectorStore)
    assert isinstance(QdrantIndex(QdrantClient(":memory:"), EMB), VectorStore)


def test_in_memory_store_preserves_rag_pipeline_and_tenant_isolation():
    store = InMemoryVectorStore(EMB)
    svc = RagService(HashGateway(), store, config=CFG)
    run(svc.setup())

    r1 = run(svc.ingest_document(BIO, "bio.md", DocumentMetadata(tenant_id="tenant-a", subject="biology")))
    r2 = run(svc.ingest_document(PHY, "phy.md", DocumentMetadata(tenant_id="tenant-b", subject="physics")))
    assert r1.status == "indexed" and r2.status == "indexed"

    q = RetrievalQuery(query_text="chloroplasts glucose", tenant_id="tenant-a", top_k=3, mode="hybrid")
    hits = run(svc.retrieve(q, use_mmr=True))
    assert hits and all(h.chunk.tenant_id == "tenant-a" for h in hits)

    ctx_a = run(svc.retrieve_context(q, use_mmr=True))
    assert ctx_a.passages
    assert all(p.citation.document_id == r1.document_id for p in ctx_a.passages)
    assert ctx_a.citations

    validations = run(
        svc.validate_citations(ctx_a.citations, [h.chunk for h in hits], tenant_id="tenant-a")
    )
    assert validations and all(v.valid for v in validations)


def test_milvus_index_lifecycle_parents_dim_and_mismatch(monkeypatch):
    _install_fake_pymilvus(monkeypatch)
    client = _FakeMilvusClient()
    idx = MilvusIndex(client, EMB)
    idx.ensure_collection()

    assert idx.name == f"cognexa_gemini_embedding_2_{DIM}"
    assert idx.parents_name == f"{idx.name}_parents"

    parents_fields = {f["name"]: f for f in client.collections[idx.parents_name]["fields"]}
    assert parents_fields["dummy_vec"]["params"]["dim"] == 2  # never invalid 1-dim vector

    bad = MilvusIndex(client, EmbeddingConfig(model="gemini-embedding-2", dimension=DIM + 8))
    bad.name = idx.name
    with pytest.raises(IndexConfigError, match="dimension"):
        bad._validate()


def test_milvus_index_upsert_search_filter_parents_and_sparse_strategy(monkeypatch):
    _install_fake_pymilvus(monkeypatch)
    client = _FakeMilvusClient()
    idx = MilvusIndex(client, EMB, sparse_strategy="hashed_ip")
    idx.ensure_collection()

    parent = ParentChunk(
        chunk_id="p-1",
        document_id="doc-1",
        tenant_id="t-1",
        version=1,
        source_name="notes.md",
        source_type="md",
        ordinal=0,
        content="Full parent passage about photosynthesis and glucose.",
        token_count=8,
    )
    child = ChildChunk(
        chunk_id="c-1",
        parent_id="p-1",
        document_id="doc-1",
        tenant_id="t-1",
        version=1,
        source_name="notes.md",
        source_type="md",
        ordinal=0,
        subject="biology",
        topic="cells",
        content="Photosynthesis produces glucose.",
        token_count=4,
    )
    rec = EmbeddingRecord(chunk_id="c-1", model=EMB.model, dimension=DIM, vector=[0.1] * DIM, content_hash="abc123")

    assert idx.upsert_parents([parent]) == 1
    assert idx.upsert_children([child], [rec], [([1, 2], [1.0, 1.5])]) == 1

    dense_hits = idx.search_dense([0.1] * DIM, tenant_id="t-1", limit=3, subject="biology", topic="cells")
    assert len(dense_hits) == 1 and dense_hits[0][0].chunk_id == "c-1"
    search_call = [c for c in client.calls if c[0] == "search"][-1][1]
    assert 'tenant_id == "t-1"' in search_call["filter"]
    assert 'subject == "biology"' in search_call["filter"]
    assert 'topic == "cells"' in search_call["filter"]

    sparse_hits = idx.search_sparse([1], [1.0], tenant_id="t-1", limit=3)
    assert len(sparse_hits) == 1

    # Tenant isolation on fetch_dense and get_parents
    assert idx.fetch_dense(["c-1"], "t-1") == {"c-1": [0.1] * DIM}
    assert idx.fetch_dense(["c-1"], "other-tenant") == {}
    assert "p-1" in idx.get_parents(["p-1"], "t-1")
    assert idx.get_parents(["p-1"], "other-tenant") == {}

    # Sparse disabled strategy skips sparse search cleanly
    idx_no_sparse = MilvusIndex(_FakeMilvusClient(), EMB, sparse_strategy="none")
    idx_no_sparse.ensure_collection()
    assert "sparse" not in {f["name"] for f in idx_no_sparse.client.collections[idx_no_sparse.name]["fields"]}
    assert idx_no_sparse.search_sparse([1], [1.0], tenant_id="t-1", limit=3) == []

    # Missing tenant_id is rejected
    with pytest.raises(ValueError, match="tenant_id"):
        _build_filter("")


def test_milvus_empty_sparse_unloaded_collection_health_and_validation(monkeypatch):
    from pymilvus import DataType as RealDataType

    client = _FakeMilvusClient()
    idx = MilvusIndex(client, EMB, sparse_strategy="hashed_ip")
    idx.ensure_collection()

    fields = {f["name"]: f for f in client.collections[idx.name]["fields"]}
    assert fields["payload"]["dtype"] == RealDataType.JSON
    assert fields["sparse"]["params"].get("nullable") is True

    # Empty sparse vector should store None (no artificial terms)
    child_sym = ChildChunk(
        chunk_id="c-sym",
        parent_id="p-1",
        document_id="doc-1",
        tenant_id="t-1",
        version=1,
        source_name="sym.md",
        source_type="md",
        ordinal=0,
        subject="math",
        topic="symbols",
        content="+++ ---",
        token_count=1,
    )
    rec_sym = EmbeddingRecord(chunk_id="c-sym", model=EMB.model, dimension=DIM, vector=[0.2] * DIM, content_hash="h-sym")
    assert idx.upsert_children([child_sym], [rec_sym], [([], [])]) == 1
    assert client.rows[idx.name]["c-sym"]["sparse"] is None

    # health() uses non-empty filter (version >= 0) and reports point count
    h = idx.health()
    assert h["ok"] is True and h["points"] == 1
    q_call = [c for c in client.calls if c[0] == "query"][-1][1]
    assert q_call["filter"] == "version >= 0"

    # Existing unloaded collections are loaded on ensure_collection()
    client.load_states[idx.name] = "NotLoad"
    client.load_states[idx.parents_name] = "NotLoad"
    idx.ensure_collection()
    loaded = [c[1]["collection_name"] for c in client.calls if c[0] == "load_collection"]
    assert idx.name in loaded and idx.parents_name in loaded

    # Oversized subject/topic/payload rejected without silent truncation
    long_topic = "x" * 300
    bad_meta = child_sym.model_copy(update={"topic": long_topic})
    with pytest.raises(IndexConfigError, match="topic"):
        idx.upsert_children([bad_meta], [rec_sym], [([1], [1.0])])

    huge_child = child_sym.model_copy(update={"content": "a" * 70_000})
    with pytest.raises(IndexConfigError, match="payload"):
        idx.upsert_children([huge_child], [rec_sym], [([1], [1.0])])


def test_ai_endpoint_marks_agent_run_failed_when_rag_connection_fails(client, db, teacher_h, monkeypatch):
    from sqlalchemy import select
    from app.models import AgentRun
    import app.api.v1.ai as ai_api

    def _boom():
        raise IndexConfigError("Zilliz Cloud unreachable")

    monkeypatch.setattr(ai_api, "get_rag_service", _boom)

    subj = client.post("/api/v1/subjects", json={"name": "Milvus Fail Test"}, headers=teacher_h).json()
    res = client.post(
        "/api/v1/ai/curricula/generate",
        json={"subject_id": subj["id"], "subject_name": "Milvus Fail Test", "grade_level": "Grade 10"},
        headers=teacher_h,
    )
    assert res.status_code == 500

    runs = list(db.scalars(select(AgentRun).where(AgentRun.agent_name == "curriculum_planner")).all())
    assert runs and all(r.status == "failed" for r in runs)
