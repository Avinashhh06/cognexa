"""Query preprocessing: normalization, script detection, optional rewriting, heuristic decomposition."""
from __future__ import annotations

import re
import unicodedata
from typing import Awaitable, Callable

Rewriter = Callable[[str], Awaitable[list[str]]]  # e.g. LLM-backed paraphrases; supplied by Account 3 / gateway
_SPLIT = re.compile(r"\?\s+|;\s+|\band also\b", re.I)


def normalize_query(q: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", q)).strip()


def detect_script(text: str) -> str:
    """Dominant Unicode script (NOT language ID). Cheap signal for routing; use a real LID model if needed."""
    counts: dict[str, int] = {}
    for ch in text:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        s = ("devanagari" if "DEVANAGARI" in name else "cjk" if "CJK" in name or "HIRAGANA" in name or "KATAKANA" in name or "HANGUL" in name
             else "arabic" if "ARABIC" in name else "cyrillic" if "CYRILLIC" in name else "latin" if "LATIN" in name else "other")
        counts[s] = counts.get(s, 0) + 1
    return max(counts, key=counts.get) if counts else "unknown"


def decompose(q: str, min_words: int = 3) -> list[str]:
    """Heuristic multi-question splitter (',', 'and' are NOT split: too risky). Returns [q] if not applicable."""
    parts = [p.strip(" ?.") for p in _SPLIT.split(q)]
    parts = [p for p in parts if len(p.split()) >= min_words]
    return parts if len(parts) > 1 else [q]


class QueryPreprocessor:
    def __init__(self, rewriter: Rewriter | None = None, decompose_queries: bool = False, max_variants: int = 4) -> None:
        self.rewriter, self.decompose_queries, self.max_variants = rewriter, decompose_queries, max_variants

    async def variants(self, query: str) -> list[str]:
        q = normalize_query(query)
        if not q:
            raise ValueError("Empty query")
        out = [q]
        if self.decompose_queries:
            out += [p for p in decompose(q) if p != q]
        if self.rewriter:
            out += [normalize_query(r) for r in await self.rewriter(q) if r and r.strip()]
        seen, uniq = set(), []
        for v in out:
            if v.casefold() not in seen:
                seen.add(v.casefold()); uniq.append(v)
        return uniq[: self.max_variants]
