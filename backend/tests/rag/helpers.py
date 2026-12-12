"""Test-only deterministic embedder: hashed bag-of-words. NOT semantic; for plumbing tests only."""
import hashlib
import re

from app.rag.interfaces import EmbeddingResponse

DIM = 64


def vec(text: str) -> list[float]:
    v = [0.0] * DIM
    for w in re.findall(r"\w+", text.lower()):
        v[int.from_bytes(hashlib.md5(w.encode()).digest()[:2], "big") % DIM] += 1.0
    return v


class HashGateway:
    def __init__(self):
        self.calls = 0

    async def embed(self, texts, *, model):
        self.calls += 1
        return EmbeddingResponse([vec(t) for t in texts], model, prompt_tokens=sum(len(t.split()) for t in texts))
