import asyncio
import os
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.rag.config import EmbeddingConfig, RagConfig, ChunkingConfig
from app.rag.evaluation.dataset import EvalExample, load_jsonl, resolve_relevant_chunks
from app.rag.evaluation.ragas_runner import build_samples, run_ragas
from app.rag.evaluation.runner import run_retrieval_eval
from app.rag.models import DocumentMetadata, GroundedContext
from app.rag.service import RagService
from app.rag.store import QdrantIndex

from helpers import DIM, HashGateway

DATA = Path(__file__).resolve().parents[2] / "scripts/rag/eval_data"
EMB = EmbeddingConfig(model="hash-test", dimension=DIM)
CFG = RagConfig(embedding=EMB, chunking=ChunkingConfig(parent_min_tokens=80, parent_max_tokens=200, child_max_tokens=60, child_overlap_tokens=8))


def build():
    svc = RagService(HashGateway(), QdrantIndex(QdrantClient(":memory:"), EMB), config=CFG)
    asyncio.run(svc.setup()); children = []
    for f in sorted((DATA / "corpus").glob("*.md")):
        b = f.read_bytes(); p = asyncio.run(svc.parse_document(b, f.name))
        children += svc.chunk_document(p, DocumentMetadata(tenant_id="e"))[1]
        assert asyncio.run(svc.ingest_document(b, f.name, DocumentMetadata(tenant_id="e"))).status == "indexed"
    return svc, children


def test_dataset_is_labelled_synthetic_and_evidence_resolves():
    ex = load_jsonl(DATA / "synthetic_eval.jsonl")
    assert len(ex) == 15 and all(e.synthetic for e in ex)
    _, children = build()
    assert all(resolve_relevant_chunks(e, children) for e in ex)  # every evidence snippet lives inside one chunk


def test_unresolved_reported_not_dropped_and_all_unresolved_raises():
    svc, children = build()
    ex = load_jsonl(DATA / "synthetic_eval.jsonl")[:2]
    bad = EvalExample(question="q", ground_truth="a", relevant_documents=["biology_cells.md"], relevant_evidence=["text that is nowhere"])
    r = asyncio.run(run_retrieval_eval(svc, ex + [bad], children, "e", k=5))
    assert r["n_evaluated"] == 2 and r["n_unresolved"] == 1 and r["unresolved_questions"] == ["q"]
    with pytest.raises(ValueError, match="No evaluable"):
        asyncio.run(run_retrieval_eval(svc, [bad], children, "e"))


def test_retrieval_eval_metrics_in_range_and_modes_work():
    svc, children = build(); ex = load_jsonl(DATA / "synthetic_eval.jsonl")
    for mode in ("dense", "sparse", "hybrid"):
        r = asyncio.run(run_retrieval_eval(svc, ex, children, "e", k=5, mode=mode))
        assert r["n_evaluated"] == 15 and 0 <= r["mrr"] <= 1 and 0 <= r["ndcg@5"] <= 1 and r["recall@5"] > 0.5 and r["latency_ms_p95"] >= r["latency_ms_p50"]


def test_ragas_samples_alignment_and_unknown_metric():
    ex = load_jsonl(DATA / "synthetic_eval.jsonl")[:1]
    ctx = GroundedContext(query="q", tenant_id="e", passages=[], citations=[], sufficient_evidence=False)
    s = build_samples(ex, [ctx], ["answer"])[0]
    assert s["user_input"] == ex[0].question and s["reference"] == ex[0].ground_truth and s["response"] == "answer"
    with pytest.raises(ValueError):
        build_samples(ex, [], [])
    with pytest.raises(ValueError, match="Unknown metrics"):
        run_ragas([s], llm=None, embeddings=None, metrics=["nope"])


@pytest.mark.skipif(not os.getenv("COGNEXA_QDRANT_URL"), reason="set COGNEXA_QDRANT_URL to run against a real Qdrant server")
def test_integration_real_qdrant_roundtrip():
    emb = EmbeddingConfig(model="hash-it", dimension=DIM)
    store = QdrantIndex(QdrantClient(url=os.environ["COGNEXA_QDRANT_URL"], api_key=os.getenv("COGNEXA_QDRANT_API_KEY")), emb, prefix="cognexa_it")
    svc = RagService(HashGateway(), store, config=RagConfig(embedding=emb)); asyncio.run(svc.setup())
    try:
        r = asyncio.run(svc.ingest_document(b"# A\n\nmitochondria make ATP.\n", "a.md", DocumentMetadata(tenant_id="it")))
        from app.rag.models import RetrievalQuery
        hits = asyncio.run(svc.retrieve_hybrid(RetrievalQuery(query_text="mitochondria ATP", tenant_id="it")))
        assert hits and hits[0].chunk.document_id == r.document_id
        assert not asyncio.run(svc.retrieve_hybrid(RetrievalQuery(query_text="mitochondria ATP", tenant_id="other")))
    finally:
        asyncio.run(svc.delete_document("it", r.document_id))
        for c in (store.name, store.parents_name):
            store.client.delete_collection(c)
