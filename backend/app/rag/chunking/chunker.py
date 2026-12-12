"""Parent-child chunking.

Strategies (ChunkingConfig.strategy):
  structure_aware  headings drive parent boundaries; tables/code stay atomic (split by rows w/ repeated
                   header only when too big); sentence-level splitting + overlap. DEFAULT.
  recursive        baseline: no heading boundaries, tables NOT atomic, recursive separator splitting.
  token            baseline: fixed token windows with overlap, tables NOT atomic.
recursive/token exist as evaluation baselines; provenance (page/slide/sheet/heading) is still kept.
Not implemented yet: semantic chunking (needs embeddings; to be justified by evaluation).
Token counts use an injectable counter (default is approximate, see tokens.py).
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from ..config import ChunkingConfig
from ..models import ChildChunk, DocumentMetadata, ParentChunk, ParsedDocument
from ..tokens import TokenCounter, count_tokens

_NS = uuid.UUID("c06e8e7a-0000-4000-8000-0000c0face03")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_TEXTY = {"paragraph", "list", "notes", "title"}


@dataclass
class _U:
    text: str
    etype: str
    tokens: int
    path: list[str]
    page: int | None = None
    slide: int | None = None
    sheet: str | None = None
    cont: bool = False  # continuation of previous piece of the same element
    meta: dict[str, Any] = field(default_factory=dict)


# ---------- splitters ----------
def _word_windows(text: str, max_tok: int, tc: TokenCounter, overlap: int = 0) -> list[str]:
    words = text.split()
    out, i = [], 0
    while i < len(words):
        j, t = i, 0
        while j < len(words) and (t + tc(words[j]) <= max_tok or j == i):
            t += tc(words[j]); j += 1
        out.append(" ".join(words[i:j]))
        if j >= len(words):
            break
        back, bt = j, 0
        while back > i + 1 and bt + tc(words[back - 1]) <= overlap:
            bt += tc(words[back - 1]); back -= 1
        i = back if back > i else j
    return out


def _pack(segs: list[str], max_tok: int, tc: TokenCounter, sep: str, overlap: int = 0) -> list[str]:
    """Greedy pack; new piece is seeded with trailing segments of the previous one (<= overlap tokens)."""
    out, cur, cur_t = [], [], 0
    for s in segs:
        t = tc(s)
        if cur and cur_t + t > max_tok:
            out.append(sep.join(cur))
            seed, st = [], 0
            for x in reversed(cur):
                xt = tc(x)
                if st + xt > overlap:
                    break
                seed.insert(0, x); st += xt
            if st + t > max_tok:
                seed, st = [], 0
            cur, cur_t = seed, st
        cur.append(s); cur_t += t
    if cur:
        out.append(sep.join(cur))
    return out


def _split_sentences(text: str, max_tok: int, tc: TokenCounter, is_list: bool, overlap: int = 0) -> list[str]:
    segs = text.split("\n") if is_list else _SENT.split(text)
    flat: list[str] = []
    for s in segs:
        flat.extend(_word_windows(s, max_tok, tc) if tc(s) > max_tok else [s])
    return _pack([s for s in flat if s.strip()], max_tok, tc, "\n" if is_list else " ", overlap)


def _split_recursive(text: str, max_tok: int, tc: TokenCounter, seps=("\n\n", "\n", ". ", " "), overlap: int = 0) -> list[str]:
    if tc(text) <= max_tok:
        return [text]
    if not seps:
        return _word_windows(text, max_tok, tc)
    sep_used = " " if seps[0] == ". " else seps[0]
    parts = [p for p in (_SENT.split(text) if seps[0] == ". " else text.split(seps[0])) if p.strip()]
    if len(parts) == 1:
        return _split_recursive(text, max_tok, tc, seps[1:])
    segs: list[str] = []
    for p in parts:
        segs.extend(_split_recursive(p, max_tok, tc, seps[1:]) if tc(p) > max_tok else [p])
    return _pack(segs, max_tok, tc, sep_used, overlap)


def _split_table(text: str, max_tok: int, tc: TokenCounter) -> list[str]:
    lines = text.split("\n")
    if len(lines) < 3:
        return _split_sentences(text, max_tok, tc, True)
    head, rows = lines[:2], lines[2:]
    ht = tc("\n".join(head))
    out, cur, cur_t = [], [], ht
    for r in rows:
        rt = tc(r)
        if cur and cur_t + rt > max_tok:
            out.append("\n".join(head + cur)); cur, cur_t = [], ht
        cur.append(r); cur_t += rt
    if cur:
        out.append("\n".join(head + cur))
    return out


# ---------- pipeline ----------
def _make_units(doc: ParsedDocument, cfg: ChunkingConfig, tc: TokenCounter) -> list[_U]:
    structured = cfg.strategy == "structure_aware"
    units: list[_U] = []
    for e in doc.elements:
        base = dict(etype=e.element_type, path=e.heading_path, page=e.page_number, slide=e.slide_number, sheet=e.sheet_name, meta=e.metadata)
        et = e.element_type
        if et == "heading":
            units.append(_U(text=e.content, tokens=tc(e.content), **base)); continue
        if et in ("table", "code") and structured:
            units.append(_U(text=e.content, tokens=tc(e.content), **base)); continue
        if cfg.strategy == "token":
            pieces = _word_windows(e.content, cfg.child_max_tokens, tc, cfg.child_overlap_tokens)
        elif cfg.strategy == "recursive":
            pieces = _split_recursive(e.content, cfg.child_max_tokens, tc, overlap=cfg.child_overlap_tokens)
        else:
            pieces = [e.content] if tc(e.content) <= cfg.child_max_tokens else _split_sentences(e.content, cfg.child_max_tokens, tc, et == "list", cfg.child_overlap_tokens)
        for i, p in enumerate(pieces):
            b = dict(base)
            b["etype"] = "paragraph" if et in ("table", "code") else et  # non-atomic baselines treat as text
            units.append(_U(text=p, tokens=tc(p), cont=(i > 0 and cfg.strategy != "token"), **b))
    return units


def _loc_changed(a: _U, b: _U) -> bool:
    return a.slide != b.slide or a.sheet != b.sheet


def _group_parents(units: list[_U], cfg: ChunkingConfig) -> list[list[_U]]:
    groups: list[list[_U]] = []
    cur: list[_U] = []
    cur_t = 0
    structured = cfg.strategy == "structure_aware"
    for u in units:
        if cur:
            hard = _loc_changed(cur[-1], u)
            soft = structured and u.etype == "heading" and cur_t >= cfg.parent_min_tokens
            over = cur_t + u.tokens > cfg.parent_max_tokens
            if hard or soft or over:
                tail: list[_U] = []
                while not hard and over and not soft and cur and cur[-1].etype == "heading" and len(cur) > 1:
                    tail.insert(0, cur.pop())  # keep heading with the content that follows
                groups.append(cur)
                cur, cur_t = tail, sum(x.tokens for x in tail)
        cur.append(u); cur_t += u.tokens
    if cur:
        groups.append(cur)
    return groups


def _join(units: list[_U]) -> str:
    out = ""
    for i, u in enumerate(units):
        out += (" " if u.cont else "\n\n") + u.text if i else u.text
    return out


def _ctype(units: list[_U]) -> str:
    kinds = {"table" if u.etype == "table" else "code" if u.etype == "code" else "text" for u in units if u.etype != "heading"}
    return kinds.pop() if len(kinds) == 1 else ("text" if not kinds else "mixed")


def _loc(units: list[_U]) -> dict[str, Any]:
    pages = [u.page for u in units if u.page is not None]
    first = next((u for u in units if u.etype != "heading"), units[0])
    return dict(page_start=min(pages) if pages else None, page_end=max(pages) if pages else None,
                slide_number=first.slide, sheet_name=first.sheet, heading_path=list(first.path))


def _child_groups(units: list[_U], cfg: ChunkingConfig, tc: TokenCounter) -> list[list[_U]]:
    structured = cfg.strategy == "structure_aware"
    exp: list[_U] = []
    for u in units:  # oversize atomic units -> row blocks / line blocks
        if structured and u.etype in ("table", "code") and u.tokens > cfg.child_max_tokens:
            parts = _split_table(u.text, cfg.child_max_tokens, tc) if u.etype == "table" else _split_sentences(u.text, cfg.child_max_tokens, tc, True)
            exp.extend(_U(text=p, etype=u.etype, tokens=tc(p), path=u.path, page=u.page, slide=u.slide, sheet=u.sheet, meta={**u.meta, "split": True}) for p in parts)
        else:
            exp.append(u)
    groups: list[list[_U]] = []
    cur: list[_U] = []
    fresh = 0  # tokens from non-carried units
    cur_t = 0

    def flush(allow_carry: bool = True) -> None:
        nonlocal cur, cur_t, fresh
        if fresh == 0:
            cur, cur_t = [], 0; return
        moved: list[_U] = []
        while len(cur) > 1 and cur[-1].etype == "heading":
            moved.insert(0, cur.pop())
        groups.append(cur)
        carry: list[_U] = []
        if allow_carry and not moved and cfg.child_overlap_tokens:
            t = 0
            for x in reversed(cur):
                if x.etype in _TEXTY and t + x.tokens <= cfg.child_overlap_tokens:
                    carry.insert(0, x); t += x.tokens
                else:
                    break
        cur = moved or carry
        cur_t = sum(x.tokens for x in cur)
        fresh = cur_t if moved else 0

    for u in exp:
        atomic = structured and u.etype in ("table", "code")
        if atomic and cur and fresh == 0:
            cur, cur_t = [], 0  # overlap text must not precede a table/code block
        if cur and cur_t + u.tokens > cfg.child_max_tokens and fresh == 0:
            cur, cur_t = [], 0  # carried overlap alone doesn't leave room: drop it
        if cur and (cur_t + u.tokens > cfg.child_max_tokens or (atomic and fresh > 0 and any(x.etype != "heading" for x in cur))):
            flush(allow_carry=not atomic)
        cur.append(u); cur_t += u.tokens; fresh += u.tokens
        if atomic:
            flush()
    if cur and fresh:
        groups.append(cur)
    return groups


def _cid(doc_id: str, version: int, kind: str, ordinal: int, content: str) -> str:
    return str(uuid.uuid5(_NS, f"{doc_id}|v{version}|{kind}|{ordinal}|{hashlib.sha1(content.encode()).hexdigest()[:16]}"))


def chunk_document(doc: ParsedDocument, meta: DocumentMetadata, cfg: ChunkingConfig | None = None,
                   token_counter: TokenCounter = count_tokens) -> tuple[list[ParentChunk], list[ChildChunk]]:
    """Deterministic: same input -> same chunk IDs (idempotent re-indexing)."""
    cfg = cfg or ChunkingConfig()
    tc = token_counter
    common = dict(document_id=doc.document_id, tenant_id=meta.tenant_id, version=meta.version,
                  source_name=doc.source_name, source_type=doc.source_type, subject=meta.subject, topic=meta.topic)
    parents: list[ParentChunk] = []
    children: list[ChildChunk] = []
    for pgroup in _group_parents(_make_units(doc, cfg, tc), cfg):
        ptext = _join(pgroup)
        if not ptext.strip() or all(u.etype == "heading" for u in pgroup):
            continue
        pid = _cid(doc.document_id, meta.version, "P", len(parents), ptext)
        parent = ParentChunk(chunk_id=pid, content=ptext, token_count=tc(ptext), ordinal=len(parents),
                             content_type=_ctype(pgroup), **_loc(pgroup), **common)
        for cg in _child_groups(pgroup, cfg, tc):
            ctext = _join(cg)
            if not ctext.strip() or all(u.etype == "heading" for u in cg):
                continue
            cid = _cid(doc.document_id, meta.version, "C", len(children), ctext)
            ch = ChildChunk(chunk_id=cid, parent_id=pid, content=ctext, token_count=tc(ctext), ordinal=len(children),
                            content_type=_ctype(cg), metadata={"context_prefix": " > ".join(_loc(cg)["heading_path"])},
                            **_loc(cg), **common)
            children.append(ch); parent.child_ids.append(cid)
        if parent.child_ids:
            parents.append(parent)
    return parents, children
