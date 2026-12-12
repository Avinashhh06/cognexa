import asyncio

import pytest
from qdrant_client import QdrantClient

from app.rag.config import ChunkingConfig, EmbeddingConfig, RagConfig, RetrievalConfig
from app.rag.errors import EmbeddingError, IndexConfigError
from app.rag.models import DocumentMetadata, RetrievalQuery
from app.rag.retrieval import CrossEncoderReranker, QueryPreprocessor, decompose, detect_script, normalize_query, rerank
from app.rag.service import RagService
from app.rag.sparse import SparseEncoder
from app.rag.store import QdrantIndex

from helpers import DIM, HashGateway

EMB = EmbeddingConfig(model="hash-test", dimension=DIM, base_delay_s=0.001)
CFG = RagConfig(embedding=EMB, chunking=ChunkingConfig(parent_min_tokens=15, parent_max_tokens=60, child_max_tokens=25, child_overlap_tokens=3),
                retrieval=RetrievalConfig(top_k=5, rerank_top_n=3, context_token_budget=800))
BIO = b"# Photosynthesis\n\nChloroplasts capture sunlight and convert carbon dioxide and water into glucose and oxygen.\n\n# Respiration\n\nMitochondria oxidise glucose to release ATP energy for the cell.\n"
PHY = b"# Motion\n\nNewton's second law states that force equals mass times acceleration.\n\n# Energy\n\nKinetic energy depends on mass and the square of velocity.\n"


def run(c): return asyncio.run(c)


def make(reranker=None, repo=None):
    store = QdrantIndex(QdrantClient(":memory:"), EMB)
    svc = RagService(HashGateway(), store, repo=repo, reranker=reranker, config=CFG)
    run(svc.setup())
    return svc


def q(text, tenant="t1", **kw): return RetrievalQuery(query_text=text, tenant_id=tenant, top_k=5, **kw)


def ingest(svc, data, name, tenant="t1", **kw):
    return run(svc.ingest_document(data, name, DocumentMetadata(tenant_id=tenant, subject=kw.pop("subject", None)), **kw))


# ---------- collection behaviour ----------
def test_collection_name_binds_model_and_dim_and_health():
    svc = make()
    assert svc.store.name == f"cognexa_hash-test_{DIM}"
    h = run(svc.health()); assert h["ok"] and h["points"] == 0


def test_dimension_mismatch_detected():
    client = QdrantClient(":memory:")
    QdrantIndex(client, EMB).ensure_collection()
    other = QdrantIndex(client, EmbeddingConfig(model="hash-test", dimension=DIM + 1))
    other.name = QdrantIndex(client, EMB).name  # simulate same name, different configured dim
    with pytest.raises(IndexConfigError, match="dimension"):
        other._validate()


def test_ensure_collection_idempotent():
    s = QdrantIndex(QdrantClient(":memory:"), EMB); s.ensure_collection(); s.ensure_collection()


def test_tenant_required():
    svc = make()
    with pytest.raises(ValueError):
        svc.store.search_sparse([1], [1.0], "", 5)
    with pytest.raises(ValueError):
        svc.store.delete_document("", "d")


# ---------- ingest / retrieval ----------
def test_ingest_status_counts_and_chunks_indexed():
    svc = make()
    r = ingest(svc, BIO, "bio.md")
    assert r.status == "indexed" and r.child_count >= 2 and r.parent_count >= 1
    assert svc.store.count("t1", r.document_id) == r.child_count
    assert run(svc.get_ingestion_status(r.document_id, "t1")).status == "indexed"
    assert run(svc.get_ingestion_status(r.document_id, "other")) is None


@pytest.mark.parametrize("mode", ["dense", "sparse", "hybrid"])
def test_retrieval_modes_find_right_doc(mode):
    svc = make(); ingest(svc, BIO, "bio.md"); ingest(svc, PHY, "phy.md")
    hits = run(svc.retrieve(q("mitochondria ATP energy", mode=mode)))
    assert hits and hits[0].chunk.source_name == "bio.md" and "Mitochondria" in hits[0].chunk.content
    assert hits[0].retrieval_source == ("fused" if mode == "hybrid" else mode)


def test_sparse_finds_exact_rare_term_hybrid_keeps_it():
    svc = make(); ingest(svc, BIO, "bio.md"); ingest(svc, PHY, "phy.md")
    hits = run(svc.retrieve_hybrid(q("Newton acceleration")))
    assert hits[0].chunk.source_name == "phy.md"


def test_tenant_isolation_no_cross_tenant_leak():
    svc = make(); ingest(svc, BIO, "bio.md", tenant="t1"); ingest(svc, PHY, "phy.md", tenant="t2")
    for mode in ("dense", "sparse", "hybrid"):
        assert all(h.chunk.tenant_id == "t1" for h in run(svc.retrieve(q("energy mass glucose", mode=mode))))
        assert all(h.chunk.tenant_id == "t2" for h in run(svc.retrieve(q("energy mass glucose", tenant="t2", mode=mode))))
    assert run(svc.retrieve(q("glucose", tenant="t3"))) == []
    ctx = run(svc.retrieve_context(q("glucose", tenant="t3")))
    assert not ctx.sufficient_evidence


def test_metadata_and_document_filters():
    svc = make()
    a = ingest(svc, BIO, "bio.md", subject="biology"); b = ingest(svc, PHY, "phy.md", subject="physics")
    assert {h.chunk.subject for h in run(svc.retrieve(q("energy", subject="physics")))} == {"physics"}
    assert {h.chunk.document_id for h in run(svc.retrieve(q("energy", document_ids=[a.document_id])))} == {a.document_id}
    assert run(svc.retrieve(q("energy", subject="chemistry"))) == []


def test_mmr_path_returns_subset_no_dupes():
    svc = make(); ingest(svc, BIO + PHY, "all.md")
    hits = run(svc.retrieve(q("energy glucose mass"), use_mmr=True))
    ids = [h.chunk.chunk_id for h in hits]
    assert ids and len(ids) == len(set(ids))


# ---------- idempotency / versioning / deletion ----------
def test_ingest_idempotent_same_content():
    svc = make(); r1 = ingest(svc, BIO, "bio.md"); calls = svc.engine.gw.calls
    r2 = ingest(svc, BIO, "bio.md")
    assert r2 == r1 and svc.engine.gw.calls == calls and svc.store.count("t1") == r1.child_count


def test_force_reingest_same_ids_no_duplicates():
    svc = make(); r1 = ingest(svc, BIO, "bio.md"); r2 = ingest(svc, BIO, "bio.md", force=True)
    assert r2.version == r1.version and svc.store.count("t1") == r1.child_count


def test_update_replaces_old_version_no_stale_vectors():
    svc = make()
    v1 = ingest(svc, BIO, "bio.md", document_id="doc-1")
    v2 = ingest(svc, BIO.replace(b"ATP energy", b"ribosome protein"), "bio.md", document_id="doc-1")
    assert v2.version == v1.version + 1 and v2.status == "indexed"
    hits = run(svc.retrieve(q("mitochondria ATP", mode="sparse")))
    assert all(h.chunk.version == 2 for h in hits)
    assert not any("ATP" in h.chunk.content for h in run(svc.retrieve(q("ATP", mode="sparse"))))
    assert svc.store.count("t1", "doc-1") == v2.child_count


def test_delete_leaves_no_vectors_and_parents():
    svc = make(); r = ingest(svc, BIO, "bio.md"); ingest(svc, PHY, "phy.md")
    run(svc.delete_document("t1", r.document_id))
    assert svc.store.count("t1", r.document_id) == 0
    assert all(h.chunk.source_name != "bio.md" for h in run(svc.retrieve(q("mitochondria glucose", mode="sparse"))))
    assert svc.store.client.count(svc.store.parents_name, exact=True).count == 1  # only phy parents remain
    assert run(svc.delete_document("t1", "never-existed")) is None


def test_delete_other_tenant_does_not_touch():
    svc = make(); r = ingest(svc, BIO, "bio.md", tenant="t1")
    run(svc.delete_document("t2", r.document_id))
    assert svc.store.count("t1", r.document_id) == r.child_count


def test_failed_ingest_recorded_not_raised_and_no_partial_index():
    svc = make()
    r = ingest(svc, b"not a pdf", "x.pdf", document_id="bad-1")
    assert r.status == "failed" and "ParsingError" in r.error
    assert run(svc.get_ingestion_status("bad-1", "t1")).status == "failed"
    assert svc.store.count("t1") == 0
    r2 = ingest(svc, b"   \n\n  ", "blank.txt", document_id="blank-1")
    assert r2.status == "failed" and "no indexable chunks" in r2.error


def test_embedding_failure_marks_failed_and_keeps_previous_version():
    svc = make(); v1 = ingest(svc, BIO, "bio.md", document_id="d1")

    class Boom:
        async def embed(self, texts, *, model): raise RuntimeError("down")
    svc.engine.gw = Boom(); svc.engine.cfg = svc.engine.cfg.model_copy(update={"max_retries": 0})
    r = ingest(svc, BIO + b"\n# Extra\n\nnew text here.\n", "bio.md", document_id="d1")
    assert r.status == "failed" and "EmbeddingError" in r.error
    assert svc.store.count("t1", "d1") == v1.child_count  # old version still searchable


# ---------- context / no-answer / citations end to end ----------
class FakeReranker:
    def __init__(self, fn): self.fn = fn
    async def score(self, query, passages): return [self.fn(query, p) for p in passages]


def test_retrieve_context_with_reranker_citations_resolve():
    rr = FakeReranker(lambda qq, p: float(sum(w in p.lower() for w in qq.lower().split())))
    svc = make(reranker=rr); ingest(svc, BIO, "bio.md"); ingest(svc, PHY, "phy.md")
    ctx = run(svc.retrieve_context(q("mitochondria glucose ATP")))
    assert ctx.sufficient_evidence and ctx.passages[0].citation.source_name == "bio.md"
    hits = run(svc.retrieve(q("mitochondria glucose ATP")))
    res = run(svc.validate_citations(ctx.citations, [h.chunk for h in hits], "t1"))
    assert all(v.valid for v in res)
    forged = ctx.citations[0].model_copy(update={"excerpt": "Ribosomes build ATP."})
    assert not run(svc.validate_citations([forged], [h.chunk for h in hits], "t1"))[0].valid


def test_no_answer_when_reranker_scores_below_threshold():
    svc = make(reranker=FakeReranker(lambda *_: -5.0)); svc.cfg.retrieval.rerank_threshold = 0.0
    svc.retriever.cfg = svc.cfg.retrieval
    ingest(svc, BIO, "bio.md")
    ctx = run(svc.retrieve_context(q("mitochondria")))
    assert not ctx.sufficient_evidence and ctx.no_answer_reason and ctx.passages == []


def test_rerank_requires_reranker_and_sorts_and_thresholds():
    svc = make(); ingest(svc, BIO, "bio.md")
    hits = run(svc.retrieve(q("glucose")))
    with pytest.raises(Exception, match="No reranker"):
        run(svc.rerank("glucose", hits))
    out = run(rerank("x", hits, FakeReranker(lambda qq, p: float(len(p))), top_n=1))
    assert len(out) == 1 and out[0].rerank_score == max(len(h.chunk.content) for h in hits)
    assert run(rerank("x", hits, FakeReranker(lambda *_: 0.1), threshold=0.5)) == []
    with pytest.raises(ValueError):
        class Bad:
            async def score(self, *_): return [1.0]
        run(rerank("x", hits * 2, Bad()))


def test_cross_encoder_adapter_is_lazy():
    ce = CrossEncoderReranker(); assert ce._model is None  # no download / import at construction


# ---------- query preprocessing / sparse ----------
def test_query_preprocessing():
    assert normalize_query("  Ｈello \n  world ") == "Hello world"
    assert detect_script("photosynthesis") == "latin" and detect_script("प्रकाश संश्लेषण") == "devanagari" and detect_script("123") == "unknown"
    assert decompose("What is ATP? How do plants make glucose?") == ["What is ATP", "How do plants make glucose"]
    assert decompose("What is ATP") == ["What is ATP"]
    with pytest.raises(ValueError):
        run(QueryPreprocessor().variants("   "))

    async def rw(qq): return ["ATP definition", "what is atp"]  # second is a case-insensitive dupe of the original
    v = run(QueryPreprocessor(rewriter=rw, decompose_queries=True).variants("What is ATP? How do plants make glucose?"))
    assert v[0] == "What is ATP? How do plants make glucose?" and "ATP definition" in v and len(v) <= 4
    assert len({x.casefold() for x in v}) == len(v)


def test_multi_query_retrieval_uses_all_variants():
    svc = make(); ingest(svc, BIO, "bio.md"); ingest(svc, PHY, "phy.md")
    svc.retriever.pre = QueryPreprocessor(decompose_queries=True)
    hits = run(svc.retrieve(q("Newton force acceleration? mitochondria ATP release?", mode="sparse")))
    assert {h.chunk.source_name for h in hits} == {"bio.md", "phy.md"}


def test_sparse_encoder_deterministic_and_casefold():
    e = SparseEncoder()
    assert e.encode_document("Cell cell CELL") == e.encode_document("cell cell cell")
    i, v = e.encode_query("a a b"); assert len(i) == 2 and v == [1.0, 1.0]
    assert e.encode_query("") == ([], [])


def test_empty_embedding_input_rejected():
    svc = make()
    with pytest.raises(EmbeddingError):
        run(svc.engine.embed_texts([" "]))


def test_evidence_prompt_and_marker_resolution():
    from app.rag.citations import format_evidence_prompt, resolve_answer_markers
    svc = make(reranker=FakeReranker(lambda qq, p: 1.0)); ingest(svc, BIO, "bio.md")
    ctx = run(svc.retrieve_context(q("mitochondria glucose")))
    prompt = format_evidence_prompt(ctx)
    assert "[1] bio.md" in prompt and "ONLY from the numbered evidence" in prompt
    ok, bad = resolve_answer_markers("Cells make ATP [1]. Also true [9] and [1].", ctx)
    assert [c.chunk_id for c in ok] == [ctx.citations[0].chunk_id] and bad == [9]
    empty = run(svc.retrieve_context(q("x", tenant="nobody")))
    assert "NO EVIDENCE" in format_evidence_prompt(empty)
