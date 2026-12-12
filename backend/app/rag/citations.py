"""Citation building, resolution against retrieved chunks, and grounded-context assembly.

Rule: a citation is valid ONLY if it resolves to a chunk that was actually retrieved, document/location
match, and its excerpt appears in that chunk (or its parent). Model-generated labels are never trusted.
"""
from __future__ import annotations

import re
from typing import Mapping, Sequence

from .config import RetrievalConfig
from .models import (ChildChunk, Citation, CitationValidation, ContextPassage, GroundedContext,
                     ParentChunk, RerankedResult)
from .retrieval.fusion import dedup
from .tokens import TokenCounter, count_tokens

_WS = re.compile(r"\s+")
_norm = lambda s: _WS.sub(" ", s).strip().lower()


def build_citation(chunk: ChildChunk, excerpt: str | None = None, max_chars: int = 300) -> Citation:
    ex = excerpt if excerpt is not None else chunk.content[:max_chars]
    return Citation(source_name=chunk.source_name, document_id=chunk.document_id, chunk_id=chunk.chunk_id,
                    excerpt=ex, page_number=chunk.page_start, slide_number=chunk.slide_number,
                    sheet_name=chunk.sheet_name, section_heading=chunk.heading_path[-1] if chunk.heading_path else None)


def validate_citations(citations: Sequence[Citation], retrieved: Sequence[ChildChunk],
                       parents: Mapping[str, ParentChunk] | None = None) -> list[CitationValidation]:
    by_id = {c.chunk_id: c for c in retrieved}
    out: list[CitationValidation] = []
    for cit in citations:
        reasons: list[str] = []
        ch = by_id.get(cit.chunk_id)
        if ch is None:
            reasons.append("chunk_id was not among retrieved chunks")
        else:
            if cit.document_id != ch.document_id:
                reasons.append("document_id does not match chunk")
            if cit.source_name != ch.source_name:
                reasons.append("source_name does not match chunk")
            if cit.page_number is not None and not (ch.page_start is not None and ch.page_start <= cit.page_number <= (ch.page_end or ch.page_start)):
                reasons.append("page_number outside chunk page range")
            if cit.slide_number is not None and cit.slide_number != ch.slide_number:
                reasons.append("slide_number does not match chunk")
            if cit.sheet_name is not None and cit.sheet_name != ch.sheet_name:
                reasons.append("sheet_name does not match chunk")
            if cit.section_heading is not None and cit.section_heading not in ch.heading_path:
                reasons.append("section_heading not in chunk heading path")
            if not cit.excerpt.strip():
                reasons.append("empty excerpt")
            else:
                hay = _norm(ch.content)
                par = parents.get(ch.parent_id) if parents else None
                if _norm(cit.excerpt) not in hay and not (par and _norm(cit.excerpt) in _norm(par.content)):
                    reasons.append("excerpt not found in chunk or its parent")
        out.append(CitationValidation(citation=cit, valid=not reasons, reasons=reasons))
    return out


def assemble_context(query: str, tenant_id: str, results: Sequence[RerankedResult],
                     parents: Mapping[str, ParentChunk], cfg: RetrievalConfig | None = None,
                     token_counter: TokenCounter = count_tokens) -> GroundedContext:
    """Parent expansion + dedup + token budget + explicit no-answer. Evidence only; no generated text."""
    cfg = cfg or RetrievalConfig()
    ranked = sorted(results, key=lambda r: -r.rerank_score)
    for r in ranked:
        if r.retrieved.chunk.tenant_id != tenant_id:
            raise ValueError("Cross-tenant chunk in results; refusing to assemble context")
    good = [r for r in ranked if r.retrieved.chunk.tenant_id == tenant_id
            and (cfg.rerank_threshold is None or r.rerank_score >= cfg.rerank_threshold)
            and r.rerank_score >= cfg.min_evidence_score]
    if not good:
        return GroundedContext(query=query, tenant_id=tenant_id, passages=[], citations=[], sufficient_evidence=False,
                               no_answer_reason="No retrieved evidence met the relevance threshold")
    passages: list[ContextPassage] = []
    seen_parents: set[str] = set()
    total = 0
    texts = []
    for r in good:
        ch = r.retrieved.chunk
        if ch.parent_id in seen_parents:
            continue  # parent already included via a better-ranked child
        par = parents.get(ch.parent_id)
        text, pid = (par.content, par.chunk_id) if par else (ch.content, ch.parent_id)
        texts.append((len(passages), text, r, ch, pid))
        seen_parents.add(ch.parent_id)
        passages.append(None)  # type: ignore[arg-type]
    keep = set(dedup([(i, t) for i, t, *_ in texts], cfg.dedup_jaccard))
    passages = []
    for i, text, r, ch, pid in texts:
        if i not in keep:
            continue
        n = token_counter(text)
        if total + n > cfg.context_token_budget:
            if not passages and n > cfg.context_token_budget:  # always keep best evidence, fall back to child text
                text, n = ch.content, token_counter(ch.content)
                if n > cfg.context_token_budget:
                    continue
            else:
                continue
        passages.append(ContextPassage(chunk_id=ch.chunk_id, parent_id=pid, text=text, token_count=n,
                                       score=r.rerank_score, citation=build_citation(ch)))
        total += n
    if not passages:
        return GroundedContext(query=query, tenant_id=tenant_id, passages=[], citations=[], sufficient_evidence=False,
                               no_answer_reason="Evidence did not fit the token budget")
    return GroundedContext(query=query, tenant_id=tenant_id, passages=passages,
                           citations=[p.citation for p in passages], sufficient_evidence=True, total_tokens=total)


# ---- helpers for Account 3 (generation lives there; verification lives here) ----
_MARK = re.compile(r"\[(\d{1,3})\]")


def format_evidence_prompt(ctx: GroundedContext) -> str:
    """Numbered evidence block. Instruct the generator to cite ONLY these [n] markers and to say it cannot answer
    when evidence is insufficient. Evidence is retrieved text, kept separate from any model-written explanation."""
    if not ctx.sufficient_evidence:
        return "NO EVIDENCE AVAILABLE. Reply that the provided sources do not contain the answer."
    blocks = []
    for i, p in enumerate(ctx.passages, 1):
        c = p.citation
        loc = (f"page {c.page_number}" if c.page_number else f"slide {c.slide_number}" if c.slide_number else
               f"sheet {c.sheet_name}" if c.sheet_name else "")
        blocks.append(f"[{i}] {c.source_name}{' | ' + loc if loc else ''}{' | ' + c.section_heading if c.section_heading else ''}\n{p.text}")
    return ("Answer ONLY from the numbered evidence below. Cite with [n] markers after each claim. "
            "If the evidence does not answer the question, say so.\n\n" + "\n\n".join(blocks))


def resolve_answer_markers(answer: str, ctx: GroundedContext) -> tuple[list[Citation], list[int]]:
    """Map [n] markers in a model answer to real citations. Unknown markers are returned as invalid (never invented)."""
    valid: list[Citation] = []
    invalid: list[int] = []
    for n in dict.fromkeys(int(m) for m in _MARK.findall(answer)):
        if 1 <= n <= len(ctx.citations):
            valid.append(ctx.citations[n - 1])
        else:
            invalid.append(n)
    return valid, invalid
