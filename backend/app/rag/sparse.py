"""Sparse lexical encoder (hashed term weights) for Qdrant sparse vectors.

Document weight = 1 + ln(tf). Query weight = 1 per unique term. IDF is applied by Qdrant
(SparseVectorParams(modifier=IDF)). Terms are hashed to 31-bit ints: collisions are possible but rare
(documented trade-off for a vocabulary-free encoder). Language-agnostic (\\w+ tokens, casefolded).
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter

_TOK = re.compile(r"\w+", re.UNICODE)


def _h(tok: str) -> int:
    return int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=4).digest(), "big") & 0x7FFFFFFF


class SparseEncoder:
    def tokens(self, text: str) -> list[str]:
        return [t.casefold() for t in _TOK.findall(text)]

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        acc: dict[int, float] = {}
        for tok, n in Counter(self.tokens(text)).items():
            i = _h(tok)
            acc[i] = acc.get(i, 0.0) + 1.0 + math.log(n)
        idx = sorted(acc)
        return idx, [acc[i] for i in idx]

    def encode_query(self, text: str) -> tuple[list[int], list[float]]:
        idx = sorted({_h(t) for t in self.tokens(text)})
        return idx, [1.0] * len(idx)
