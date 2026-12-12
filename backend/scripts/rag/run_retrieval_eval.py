"""Offline retrieval benchmark on the SYNTHETIC corpus using in-memory Qdrant.

Embedder here is a deterministic hashed bag-of-words (offline, NOT semantic). Results therefore measure plumbing +
lexical behaviour only. For real numbers run with a real embedding gateway adapter and real documents.
Usage:  cd backend && python scripts/rag/run_retrieval_eval.py [--out docs/rag/eval_results_synthetic.json]
"""
import argparse
import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from qdrant_client import QdrantClient  # noqa: E402

from app.rag.config import ChunkingConfig, EmbeddingConfig, RagConfig  # noqa: E402
from app.rag.evaluation.dataset import load_jsonl  # noqa: E402
from app.rag.evaluation.runner import run_retrieval_eval  # noqa: E402
from app.rag.interfaces import EmbeddingResponse  # noqa: E402
from app.rag.models import DocumentMetadata  # noqa: E402
from app.rag.service import RagService  # noqa: E402
from app.rag.store import QdrantIndex  # noqa: E402

DIM = 256


def _vec(t: str) -> list[float]:
    v = [0.0] * DIM
    for w in re.findall(r"\w+", t.lower()):
        v[int.from_bytes(hashlib.md5(w.encode()).digest()[:2], "big") % DIM] += 1.0
    return v


class HashingGateway:
    async def embed(self, texts, *, model):
        return EmbeddingResponse([_vec(t) for t in texts], model)


async def main(out: Path | None, k: int) -> None:
    emb = EmbeddingConfig(model="hashing-bow-offline", dimension=DIM)
    cfg = RagConfig(embedding=emb, chunking=ChunkingConfig(parent_min_tokens=80, parent_max_tokens=200, child_max_tokens=60, child_overlap_tokens=8))
    svc = RagService(HashingGateway(), QdrantIndex(QdrantClient(":memory:"), emb), config=cfg)
    await svc.setup()
    children = []
    for f in sorted((HERE / "eval_data/corpus").glob("*.md")):
        data = f.read_bytes()
        parsed = await svc.parse_document(data, f.name)
        _, ch = svc.chunk_document(parsed, DocumentMetadata(tenant_id="eval"))
        children += ch
        r = await svc.ingest_document(data, f.name, DocumentMetadata(tenant_id="eval"))
        assert r.status == "indexed", r
    examples = load_jsonl(HERE / "eval_data/synthetic_eval.jsonl")
    results = [await run_retrieval_eval(svc, examples, children, "eval", k, m, mmr) for m, mmr in
               (("dense", False), ("sparse", False), ("hybrid", False), ("hybrid", True))]
    print(f"SYNTHETIC corpus: {len(children)} child chunks, {len(examples)} questions, hashing embedder (not semantic), k={k}")
    print(f"{'mode':<12}{'n':>3}{'unres':>6}{'R@k':>7}{'P@k':>7}{'MRR':>7}{'nDCG':>7}{'p50ms':>8}{'p95ms':>8}")
    for r in results:
        print(f"{r['mode']:<12}{r['n_evaluated']:>3}{r['n_unresolved']:>6}{r[f'recall@{k}']:>7.3f}{r[f'precision@{k}']:>7.3f}{r['mrr']:>7.3f}{r[f'ndcg@{k}']:>7.3f}{r['latency_ms_p50']:>8.1f}{r['latency_ms_p95']:>8.1f}")
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"synthetic": True, "embedder": "hashing-bow-offline (not semantic)", "results": results}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path); ap.add_argument("--k", type=int, default=5)
    a = ap.parse_args(); asyncio.run(main(a.out, a.k))
