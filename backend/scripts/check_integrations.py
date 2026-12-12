"""Verify live OpenAI + Qdrant credentials from your .env before starting the stack.

Run from the repo root (reads ./.env) or backend/:
    python backend/scripts/check_integrations.py
Exit code 0 = everything reachable, 1 = something failed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def load_env() -> None:
    for candidate in (ROOT / ".env", ROOT / "backend" / ".env"):
        if candidate.exists():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


def ok(msg: str) -> None:
    print(f"  [OK]   {msg}")


def fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")


def check_openai() -> bool:
    print("OpenAI")
    key = os.getenv("OPENAI_API_KEY", "")
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    if os.getenv("LLM_PROVIDER", "openai") != "openai":
        print("  [SKIP] LLM_PROVIDER is not 'openai'")
        return True
    if not key.startswith("sk-"):
        fail("OPENAI_API_KEY is empty or does not start with 'sk-'")
        return False
    headers = {"Authorization": f"Bearer {key}"}
    good = True
    try:
        model = os.getenv("OPENAI_GENERATION_MODEL", "gpt-4.1-mini")
        r = httpx.post(f"{base}/chat/completions", headers=headers, timeout=30,
                       json={"model": model, "messages": [{"role": "user", "content": "Reply with: ok"}], "max_tokens": 5})
        (ok if r.status_code == 200 else fail)(f"chat model '{model}' -> HTTP {r.status_code}" + ("" if r.status_code == 200 else f" {r.text[:160]}"))
        good &= r.status_code == 200
        emb = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        r = httpx.post(f"{base}/embeddings", headers=headers, timeout=30, json={"model": emb, "input": "cognexa"})
        dim = len(r.json()["data"][0]["embedding"]) if r.status_code == 200 else 0
        (ok if r.status_code == 200 else fail)(f"embedding model '{emb}' -> HTTP {r.status_code}" + (f", dimension {dim}" if dim else f" {r.text[:160]}"))
        good &= r.status_code == 200
        if dim and dim != int(os.getenv("RAG_EMBEDDING_DIMENSION", "1536")):
            fail(f"embedding dimension {dim} != RAG_EMBEDDING_DIMENSION; set them equal before indexing")
            good = False
    except httpx.HTTPError as exc:
        fail(f"network error: {exc}")
        return False
    return good


def check_qdrant() -> bool:
    print("Qdrant")
    from qdrant_client import QdrantClient

    url = os.getenv("QDRANT_CLOUD_URL") or os.getenv("COGNEXA_QDRANT_URL") or os.getenv("QDRANT_URL", "http://localhost:6333")
    key = os.getenv("QDRANT_API_KEY") or os.getenv("COGNEXA_QDRANT_API_KEY") or None
    try:
        cols = QdrantClient(url=url, api_key=key, timeout=15).get_collections().collections
        ok(f"connected to {url} ({len(cols)} collections)")
        return True
    except Exception as exc:  # noqa: BLE001 - diagnostic script
        fail(f"cannot reach {url}: {exc}")
        return False


if __name__ == "__main__":
    load_env()
    results = [check_openai(), check_qdrant()]
    print("\nAll good." if all(results) else "\nFix the failures above, then re-run.")
    sys.exit(0 if all(results) else 1)
