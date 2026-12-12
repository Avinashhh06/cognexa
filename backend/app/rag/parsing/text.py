"""TXT and Markdown parsers."""
from __future__ import annotations

import re

from ..config import ParsingConfig
from .base import Collector

_HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_LIST = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_FENCE = re.compile(r"^\s*(```|~~~)")


def parse_txt(text: str, c: Collector) -> tuple[str | None, dict]:
    for para in re.split(r"\n\s*\n", text):
        c.add("paragraph", re.sub(r"[ \t]*\n[ \t]*", " ", para.strip()))
    if not c.elements:
        c.warn("no_content", "Text file contains no extractable text")
    return None, {}


def parse_markdown(text: str, c: Collector) -> tuple[str | None, dict]:
    meta: dict = {}
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":  # YAML-ish front matter
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                for ln in lines[1:i]:
                    if ":" in ln:
                        k, v = ln.split(":", 1)
                        meta[k.strip()] = v.strip().strip("'\"")
                lines = lines[i + 1:]
                break
        else:
            c.warn("unclosed_front_matter", "Front matter opened with --- but never closed; treated as body")
    buf: list[str] = []
    kind = None  # paragraph | list | table
    code: list[str] | None = None
    fence = ""

    def flush() -> None:
        nonlocal buf, kind
        if buf:
            if kind == "paragraph":
                c.add("paragraph", " ".join(s.strip() for s in buf))
            elif kind == "list":
                c.add("list", "\n".join(buf))
            elif kind == "table":
                c.add("table", "\n".join(buf))
        buf, kind = [], None

    for ln in lines:
        m = _FENCE.match(ln)
        if code is not None:
            if m and m.group(1) == fence:
                c.add("code", "\n".join(code)); code = None
            else:
                code.append(ln)
            continue
        if m:
            flush(); code, fence = [], m.group(1); continue
        h = _HEAD.match(ln)
        if h:
            flush(); c.heading(len(h.group(1)), h.group(2)); continue
        if not ln.strip():
            flush(); continue
        if ln.lstrip().startswith("|"):
            if kind != "table": flush(); kind = "table"
            buf.append(ln.strip())
        elif _LIST.match(ln):
            if kind != "list": flush(); kind = "list"
            buf.append(ln.rstrip())
        elif kind == "list" and ln.startswith((" ", "\t")):
            buf.append(ln.rstrip())
        else:
            if kind != "paragraph": flush(); kind = "paragraph"
            buf.append(ln)
    flush()
    if code is not None:
        c.warn("unclosed_code_fence", "Code fence never closed; remaining text kept as code")
        c.add("code", "\n".join(code))
    title = meta.get("title")
    if not title:
        h1 = next((e.content for e in c.elements if e.element_type == "heading" and e.metadata.get("level") == 1), None)
        title = h1
    if not c.elements:
        c.warn("no_content", "Markdown file contains no extractable content")
    return title, meta
