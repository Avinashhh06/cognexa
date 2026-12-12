"""PPTX parser: slide titles, text, tables, speaker notes, slide numbers."""
from __future__ import annotations

import io

from .base import Collector, render_table


def _walk(shapes):
    for s in shapes:
        if s.shape_type == 6 and hasattr(s, "shapes"):  # group
            yield from _walk(s.shapes)
        else:
            yield s


def parse_pptx(data: bytes, c: Collector) -> tuple[str | None, dict]:
    from pptx import Presentation

    prs = Presentation(io.BytesIO(data))
    cp = prs.core_properties
    title = (cp.title or "").strip() or None
    meta = {"author": cp.author or "", "slide_count": len(prs.slides)}
    for n, slide in enumerate(prs.slides, 1):
        c.tracker._stack.clear()  # each slide is its own section
        st = slide.shapes.title
        stitle = st.text_frame.text.strip() if st is not None and st.has_text_frame else ""
        c.heading(1, stitle or f"Slide {n}", slide_number=n)
        if not stitle:
            c.warn("untitled_slide", "Slide has no title; using generic label", f"slide {n}")
        if not title and n == 1 and stitle:
            title = stitle
        for shp in _walk(slide.shapes):
            if st is not None and shp.shape_id == st.shape_id:
                continue
            if getattr(shp, "has_table", False) and shp.has_table:
                rows = [[cell.text.strip() for cell in r.cells] for r in shp.table.rows]
                rows = [r for r in rows if any(r)]
                if rows:
                    c.add("table", render_table(rows[0], rows[1:]), {"columns": rows[0]}, slide_number=n)
            elif getattr(shp, "has_text_frame", False) and shp.has_text_frame:
                text = "\n".join(p.text.strip() for p in shp.text_frame.paragraphs if p.text.strip())
                c.add("paragraph", text, slide_number=n)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame
            if notes is not None and notes.text.strip():
                c.add("notes", notes.text, slide_number=n)
    if not prs.slides:
        c.warn("no_content", "Presentation has no slides")
    return title, meta
