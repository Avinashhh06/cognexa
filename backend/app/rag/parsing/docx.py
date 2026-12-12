"""DOCX parser: headings, paragraphs, lists, tables, core properties, in body order."""
from __future__ import annotations

import io
import re

from .base import Collector, render_table


def parse_docx(data: bytes, c: Collector) -> tuple[str | None, dict]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(io.BytesIO(data))
    cp = doc.core_properties
    meta = {k: str(v) for k, v in {"author": cp.author, "subject": cp.subject,
            "created": cp.created, "modified": cp.modified}.items() if v}
    title = (cp.title or "").strip() or None
    items: list[str] = []

    def flush_list() -> None:
        nonlocal items
        if items:
            c.add("list", "\n".join(items)); items = []

    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, doc)
            text = p.text.strip()
            style = (p.style.name if p.style is not None else "") or ""
            if not text:
                continue
            m = re.match(r"Heading (\d)", style)
            if m or style == "Title":
                flush_list()
                c.heading(int(m.group(1)) if m else 1, text)
                if style == "Title" and not title:
                    title = text
            elif style.startswith("List"):
                items.append(f"- {text}")
            else:
                flush_list(); c.add("paragraph", text)
        elif tag == "tbl":
            flush_list()
            t = Table(child, doc)
            rows = [[cell.text.strip() for cell in r.cells] for r in t.rows]
            rows = [r for r in rows if any(r)]
            if rows:
                c.add("table", render_table(rows[0], rows[1:]), {"columns": rows[0], "n_rows": len(rows) - 1})
    flush_list()
    if not c.elements:
        c.warn("no_content", "DOCX contains no extractable text")
    return title, meta
