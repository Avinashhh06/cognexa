import asyncio

import pytest

from app.rag.config import EmbeddingConfig
from app.rag.embedding import EmbeddingEngine, InMemoryEmbeddingCache, embed_text_for
from app.rag.errors import EmbeddingDimensionError, EmbeddingError
from app.rag.interfaces import EmbeddingResponse
from app.rag.models import ChildChunk

CFG = EmbeddingConfig(model="m", dimension=4, batch_size=2, base_delay_s=0.001, max_delay_s=0.002, max_retries=3)


class FakeGW:
    def __init__(self, fail_first=0, dim=4, model="m"):
        self.calls, self.fail_first, self.dim, self.model = [], fail_first, dim, model

    async def embed(self, texts, *, model):
        self.calls.append(list(texts))
        if self.fail_first > 0:
            self.fail_first -= 1
            raise RuntimeError("429 rate limited")
        return EmbeddingResponse([[float(len(t))] + [0.0] * (self.dim - 1) for t in texts], self.model, prompt_tokens=len(texts))


def chunk(i, text, prefix=""):
    return ChildChunk(chunk_id=f"c{i}", parent_id="p", document_id="d", tenant_id="t", source_name="s", source_type="txt",
                      content=text, token_count=1, ordinal=i, metadata={"context_prefix": prefix})


def test_batching_order_and_usage():
    gw = FakeGW(); eng = EmbeddingEngine(gw, CFG)
    vecs = asyncio.run(eng.embed_texts(["a", "bb", "ccc", "dddd", "eeeee"]))
    assert [v[0] for v in vecs] == [1, 2, 3, 4, 5]
    assert sorted(len(c) for c in gw.calls) == [1, 2, 2] and eng.prompt_tokens == 5


def test_token_budget_splits_batches():
    gw = FakeGW(); eng = EmbeddingEngine(gw, CFG.model_copy(update={"max_tokens_per_batch": 3, "batch_size": 10}))
    asyncio.run(eng.embed_texts(["one two", "three four", "five six"]))
    assert len(gw.calls) == 3


def test_retry_then_success_and_exhaustion():
    gw = FakeGW(fail_first=2); assert asyncio.run(EmbeddingEngine(gw, CFG).embed_texts(["x"])) and len(gw.calls) == 3
    with pytest.raises(EmbeddingError, match="after 4 attempts"):
        asyncio.run(EmbeddingEngine(FakeGW(fail_first=99), CFG).embed_texts(["x"]))


def test_empty_text_rejected_before_any_call():
    gw = FakeGW()
    for bad in ("", "   "):
        with pytest.raises(EmbeddingError, match="Empty text"):
            asyncio.run(EmbeddingEngine(gw, CFG).embed_texts(["ok", bad]))
    assert gw.calls == []


def test_dimension_and_model_mismatch_not_retried():
    gw = FakeGW(dim=3)
    with pytest.raises(EmbeddingDimensionError):
        asyncio.run(EmbeddingEngine(gw, CFG).embed_texts(["x"]))
    assert len(gw.calls) == 1
    with pytest.raises(EmbeddingError, match="expected 'm'"):
        asyncio.run(EmbeddingEngine(FakeGW(model="other"), CFG).embed_texts(["x"]))


def test_cache_avoids_second_call():
    gw = FakeGW(); eng = EmbeddingEngine(gw, CFG, cache=InMemoryEmbeddingCache())
    asyncio.run(eng.embed_texts(["a", "b"])); n = len(gw.calls)
    asyncio.run(eng.embed_texts(["a", "b"]))
    assert len(gw.calls) == n


def test_embed_chunks_uses_heading_prefix_and_records():
    gw = FakeGW(); eng = EmbeddingEngine(gw, CFG)
    cs = [chunk(1, "body", "A > B"), chunk(2, "plain")]
    recs = asyncio.run(eng.embed_chunks(cs))
    assert embed_text_for(cs[0]) == "A > B\n\nbody" and embed_text_for(cs[1]) == "plain"
    assert [r.chunk_id for r in recs] == ["c1", "c2"] and all(r.dimension == 4 and r.model == "m" for r in recs)
