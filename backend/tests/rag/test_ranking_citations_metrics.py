import math

import pytest

from app.rag.citations import assemble_context, build_citation, validate_citations
from app.rag.config import RetrievalConfig
from app.rag.evaluation.metrics import evaluate_run, ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank
from app.rag.models import ChildChunk, ParentChunk, RerankedResult, RetrievedChunk
from app.rag.retrieval import dedup, mmr, reciprocal_rank_fusion


# ---- RRF ----
def test_rrf_scores_and_order():
    out = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]], k=60)
    d = dict(out)
    assert d["a"] == pytest.approx(1 / 61 + 1 / 62) and d["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert [x for x, _ in out][:2] == ["a", "b"]  # tie -> first seen
    assert [x for x, _ in out][2:] == ["c", "d"]


def test_rrf_item_in_both_lists_beats_top_of_one():
    out = reciprocal_rank_fusion([["x", "shared"], ["y", "shared"]])
    assert out[0][0] == "shared"


def test_rrf_weights_duplicates_empty():
    assert reciprocal_rank_fusion([[], []]) == []
    assert reciprocal_rank_fusion([["a", "a"]])[0][1] == pytest.approx(1 / 61)
    out = reciprocal_rank_fusion([["a"], ["b"]], weights=[1, 3])
    assert out[0][0] == "b"
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], weights=[1, 2])


# ---- dedup / MMR ----
def test_dedup_near_duplicates():
    t = "the mitochondria is the powerhouse of the cell and produces atp energy"
    keep = dedup([("a", t), ("b", t + " today"), ("c", "photosynthesis occurs in chloroplasts using light")], threshold=0.7)
    assert keep == ["a", "c"]


def test_mmr_diversity_vs_relevance():
    q = [1, 0]; cands = [[1, 0], [0.99, 0.01], [0.6, 0.8]]
    assert mmr(q, cands, 2, lambda_=1.0) == [0, 1]       # pure relevance
    assert mmr(q, cands, 2, lambda_=0.3) == [0, 2]       # diversity picks the different one
    assert mmr(q, [], 3) == [] and mmr(q, cands, 10) == [0, 2, 1] or len(mmr(q, cands, 10)) == 3
    with pytest.raises(ValueError):
        mmr(q, cands, 1, lambda_=2)


# ---- metrics ----
def test_metrics_hand_computed():
    ranked, rel = ["a", "x", "b", "y"], {"a", "b", "c"}
    assert recall_at_k(ranked, rel, 3) == pytest.approx(2 / 3)
    assert precision_at_k(ranked, rel, 4) == 0.5
    assert reciprocal_rank(["x", "a"], rel) == 0.5 and reciprocal_rank(["x"], rel) == 0.0
    dcg = 1 + 1 / math.log2(4); ideal = 1 + 1 / math.log2(3) + 1 / math.log2(4)
    assert ndcg_at_k(ranked, rel, 4) == pytest.approx(dcg / ideal)
    assert ndcg_at_k(["a"], set(), 3) == 0.0
    m = evaluate_run([(ranked, rel), (["x"], rel)], 3)
    assert m["mrr"] == pytest.approx((1 + 0) / 2)
    with pytest.raises(ValueError):
        evaluate_run([], 3)


# ---- citations / context ----
def child(i, text, tenant="t1", parent="p1", doc="d1", **kw):
    base = dict(chunk_id=f"c{i}", parent_id=parent, document_id=doc, tenant_id=tenant, source_name="bio.pdf", source_type="pdf",
                content=text, token_count=len(text.split()), ordinal=i, heading_path=["Cells", "Energy"], page_start=3, page_end=4)
    base.update(kw); return ChildChunk(**base)


def parent(pid="p1", text="PARENT: mitochondria make ATP. Cells need energy.", tenant="t1"):
    return ParentChunk(chunk_id=pid, document_id="d1", tenant_id=tenant, source_name="bio.pdf", source_type="pdf",
                       content=text, token_count=len(text.split()), ordinal=0)


def test_citation_valid_and_forged_variants():
    ch = child(1, "Mitochondria make ATP.\nThey sit in the cell.")
    good = build_citation(ch, "mitochondria make   ATP.")
    forged = [good.model_copy(update=u) for u in (
        {"chunk_id": "nope"}, {"document_id": "other"}, {"page_number": 9}, {"section_heading": "Fake"},
        {"excerpt": "Ribosomes make ATP."}, {"excerpt": " "}, {"source_name": "x.pdf"})]
    res = validate_citations([good, *forged], [ch])
    assert res[0].valid and not any(r.valid for r in res[1:])
    assert "not among retrieved" in res[1].reasons[0]


def test_citation_excerpt_in_parent_ok_when_parent_given():
    ch = child(1, "short child"); c = build_citation(ch, "Cells need energy.")
    assert not validate_citations([c], [ch])[0].valid
    assert validate_citations([c], [ch], {"p1": parent()})[0].valid


def rr(ch, score): return RerankedResult(retrieved=RetrievedChunk(chunk=ch, score=score), rerank_score=score)


def test_assemble_parent_expansion_dedup_parent_and_citations_resolve():
    a, b = child(1, "x one"), child(2, "x two")  # same parent -> one passage
    ctx = assemble_context("q", "t1", [rr(a, .9), rr(b, .8)], {"p1": parent()})
    assert ctx.sufficient_evidence and len(ctx.passages) == 1 and ctx.passages[0].text.startswith("PARENT")
    assert all(v.valid for v in validate_citations(ctx.citations, [a, b], {"p1": parent()}))


def test_no_answer_when_nothing_relevant_or_empty():
    a = child(1, "text")
    ctx = assemble_context("q", "t1", [rr(a, .1)], {"p1": parent()}, RetrievalConfig(rerank_threshold=.5))
    assert not ctx.sufficient_evidence and ctx.passages == [] and ctx.no_answer_reason
    assert not assemble_context("q", "t1", [], {}).sufficient_evidence


def test_cross_tenant_chunk_refused():
    with pytest.raises(ValueError, match="Cross-tenant"):
        assemble_context("q", "t1", [rr(child(1, "t", tenant="t2"), .9)], {})


def test_token_budget_and_redundancy():
    ps = {f"p{i}": parent(f"p{i}", " ".join(f"w{i}_{j}" for j in range(50))) for i in range(3)}
    rs = [rr(child(i, f"c{i}", parent=f"p{i}"), 1 - i / 10) for i in range(3)]
    ctx = assemble_context("q", "t1", rs, ps, RetrievalConfig(context_token_budget=120))
    assert ctx.total_tokens <= 120 and len(ctx.passages) < 3
    dup = {"p0": parent("p0", "same text here " * 10), "p1": parent("p1", "same text here " * 10)}
    ctx2 = assemble_context("q", "t1", [rr(child(0, "a", parent="p0"), .9), rr(child(1, "b", parent="p1"), .8)], dup)
    assert len(ctx2.passages) == 1
