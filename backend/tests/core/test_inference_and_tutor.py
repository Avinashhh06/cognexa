"""Tests for Gemini/OpenAI embedding parsing, dimension validation, and tutor session naming."""
from __future__ import annotations

import asyncio
import pytest

from app.core.errors import UpstreamError
from app.rag.config import EmbeddingConfig
from app.rag.embedding import EmbeddingEngine
from app.rag.errors import EmbeddingDimensionError
from app.rag.models import ChildChunk
from app.services.inference.adapters import RagInferenceAdapter
from app.services.inference.mock_provider import MockInferenceGateway
from app.services.inference.openai_provider import OpenAIInferenceGateway


def _make_gw() -> OpenAIInferenceGateway:
    return OpenAIInferenceGateway(api_key="test-key", embedding_model="gemini-embedding-2")


def test_embed_with_and_without_index(monkeypatch):
    gw = _make_gw()

    # 1. With index field (out-of-order -> sorted by index)
    def fake_sync_indexed(path, payload, timeout_s=None):
        return {
            "model": "gemini-embedding-2",
            "data": [
                {"index": 1, "embedding": [0.2, 0.2]},
                {"index": 0, "embedding": [0.1, 0.1]},
            ],
            "usage": {"prompt_tokens": 4},
        }, "req-1"

    monkeypatch.setattr(gw, "_post_sync", fake_sync_indexed)
    res_idx = gw.embed(["first", "second"])
    assert res_idx.vectors == [[0.1, 0.1], [0.2, 0.2]]

    # 2. Without index field (Gemini OpenAI-compat -> preserves order)
    async def fake_async_no_index(path, payload, timeout_s=None):
        return {
            "model": "gemini-embedding-2",
            "data": [
                {"object": "embedding", "embedding": [0.3, 0.3]},
                {"object": "embedding", "embedding": [0.4, 0.4]},
            ],
        }, "req-2"

    monkeypatch.setattr(gw, "_post_async", fake_async_no_index)
    res_no_idx = asyncio.run(gw.aembed(["a", "b"]))
    assert res_no_idx.vectors == [[0.3, 0.3], [0.4, 0.4]]

    # 3. Missing embedding raises UpstreamError
    def fake_missing_emb(path, payload, timeout_s=None):
        return {"data": [{"object": "embedding"}]}, "req-3"

    monkeypatch.setattr(gw, "_post_sync", fake_missing_emb)
    with pytest.raises(UpstreamError):
        gw.embed(["bad"])


def test_embedding_dimension_validation():
    chunk = ChildChunk(
        chunk_id="c1",
        parent_id="p1",
        document_id="d1",
        tenant_id="t1",
        source_name="doc.md",
        source_type="md",
        ordinal=0,
        content="Mitochondria produce ATP.",
        token_count=4,
    )
    gw_3072 = RagInferenceAdapter(MockInferenceGateway(embedding_model="gemini-embedding-2", embedding_dim=3072))
    engine_3072 = EmbeddingEngine(gw_3072, EmbeddingConfig(model="gemini-embedding-2", dimension=3072))
    recs = asyncio.run(engine_3072.embed_chunks([chunk]))
    assert len(recs) == 1
    assert len(recs[0].vector) == 3072

    gw_1536 = RagInferenceAdapter(MockInferenceGateway(embedding_model="gemini-embedding-2", embedding_dim=1536))
    engine_mismatch = EmbeddingEngine(gw_1536, EmbeddingConfig(model="gemini-embedding-2", dimension=3072, max_retries=0))
    with pytest.raises(EmbeddingDimensionError):
        asyncio.run(engine_mismatch.embed_chunks([chunk]))


def test_tutor_session_custom_and_default_title(client, student_h):
    r_custom = client.post("/api/v1/ai/tutor/sessions", json={"title": "Biology Revision"}, headers=student_h)
    assert r_custom.status_code == 201, r_custom.text
    assert r_custom.json()["title"] == "Biology Revision"

    r_default = client.post("/api/v1/ai/tutor/sessions", json={}, headers=student_h)
    assert r_default.status_code == 201, r_default.text
    assert r_default.json()["title"] == "Study Session"
