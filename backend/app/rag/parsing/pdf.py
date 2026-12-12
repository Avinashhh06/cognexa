"""PDF parser (PyMuPDF): page numbers, multi-column ordering, tables, heading detection, optional OCR."""
from __future__ import annotations

import re
from collections import Counter

import pymupdf

from ..config import ParsingConfig
from .base import Collector, render_table


def _block_info(block: dict) -> tuple[str, float, bool, int]:
    lines, sizes, bold_chars, chars = [], [], 0, 0
    for ln in block.get("lines", []):
        txt = "".join(s["text"] for s in ln["spans"]).strip()
        if txt:
            lines.append(txt)
        for s in ln["spans"]:
            n = len(s["text"].strip())
            chars += n
            sizes.append(round(s["size"], 1))
            if (s["flags"] & 16) or "bold" in s["font"].lower():
                bold_chars += n
    text = "\n".join(lines)
    return text, (max(sizes) if sizes else 0.0), (chars > 0 and bold_chars >= 0.9 * chars), len(lines)


def _body_size(doc: "pymupdf.Document", sample: int = 20) -> float:
    cnt: Counter = Counter()
    for i in range(min(len(doc), sample)):
        for b in doc[i].get_text("dict")["blocks"]:
            if b.get("type") == 0:
                for ln in b["lines"]:
                    for s in ln["spans"]:
                        cnt[round(s["size"], 1)] += len(s["text"].strip())
    return cnt.most_common(1)[0][0] if cnt else 11.0


def _order(items: list[dict], page_w: float) -> list[dict]:
    """Reading order: y-sorted; between full-width items, order two columns left then right."""
    items = sorted(items, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    out: list[dict] = []
    seg: list[dict] = []
    mid, tol = page_w / 2, page_w * 0.02

    def flush() -> None:
        left = [b for b in seg if b["bbox"][2] <= mid + tol]
        right = [b for b in seg if b["bbox"][0] >= mid - tol and b not in left]
        if len(left) >= 2 and len(right) >= 2 and len(left) + len(right) == len(seg):
            out.extend(sorted(left, key=lambda b: b["bbox"][1]) + sorted(right, key=lambda b: b["bbox"][1]))
        else:
            out.extend(seg)
        seg.clear()

    for b in items:
        wide = b["kind"] == "table" or (b["bbox"][2] - b["bbox"][0]) > 0.65 * page_w
        if wide:
            flush(); out.append(b)
        else:
            seg.append(b)
    flush()
    return out


def parse_pdf(data: bytes, c: Collector, cfg: ParsingConfig) -> tuple[str | None, dict]:
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        if doc.needs_pass:
            raise ValueError("PDF is password-protected")
        body = _body_size(doc)
        md = doc.metadata or {}
        meta = {k: v for k, v in {"author": md.get("author"), "subject": md.get("subject"),
                "page_count": len(doc), "toc_entries": len(doc.get_toc())}.items() if v}
        title = (md.get("title") or "").strip() or None
        for pno, page in enumerate(doc, 1):
            loc = f"page {pno}"
            try:
                items: list[dict] = []
                tbboxes: list[pymupdf.Rect] = []
                try:
                    for t in page.find_tables().tables:
                        rows = [["" if v is None else str(v) for v in r] for r in t.extract()]
                        rows = [r for r in rows if any(x.strip() for x in r)]
                        if rows:
                            tbboxes.append(pymupdf.Rect(t.bbox))
                            items.append({"kind": "table", "bbox": tuple(t.bbox), "rows": rows})
                except Exception as e:  # table detection is best-effort but never silent
                    c.warn("table_extraction_failed", f"{type(e).__name__}: {e}", loc)
                ph = page.rect.height
                for b in page.get_text("dict")["blocks"]:
                    if b.get("type") != 0:
                        continue
                    r = pymupdf.Rect(b["bbox"])
                    cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
                    if any(tb.contains(pymupdf.Point(cx, cy)) for tb in tbboxes):
                        continue  # text belongs to a table
                    text, size, bold, nlines = _block_info(b)
                    if not text.strip():
                        continue
                    if re.fullmatch(r"\s*\d{1,4}\s*", text) and (cy < 0.07 * ph or cy > 0.93 * ph):
                        continue  # bare page number in margin
                    items.append({"kind": "text", "bbox": tuple(b["bbox"]), "text": text, "size": size, "bold": bold, "nlines": nlines})
                if not items:
                    text = ""
                    if page.get_images():
                        if cfg.ocr_enabled:
                            try:
                                tp = page.get_textpage_ocr(full=True)
                                text = page.get_text("text", textpage=tp)
                            except Exception as e:
                                c.warn("ocr_failed", f"OCR unavailable or failed: {type(e).__name__}: {e}", loc)
                        else:
                            c.warn("scanned_page_no_text", "Page has images but no text layer; OCR is disabled", loc)
                    else:
                        c.warn("empty_page", "Page has no extractable content", loc)
                    if text.strip():
                        c.add("paragraph", text, {"ocr": True}, page_number=pno)
                    continue
                for b in _order(items, page.rect.width):
                    if b["kind"] == "table":
                        rows = b["rows"]
                        c.add("table", render_table(rows[0], rows[1:]), {"columns": rows[0], "n_rows": len(rows) - 1}, page_number=pno)
                        continue
                    flat = " ".join(b["text"].split("\n"))
                    flat = re.sub(r"(\w)- (\w)", r"\1\2", flat)
                    short = len(flat) <= 150 and b["nlines"] <= 3
                    if short and (b["size"] >= body * 1.15 or (b["bold"] and b["size"] >= body and len(flat) <= 100)):
                        ratio = b["size"] / body
                        level = 1 if ratio >= 1.6 else 2 if ratio >= 1.3 else 3
                        c.heading(level, flat, page_number=pno)
                        if not title and level == 1:
                            title = flat
                    else:
                        c.add("paragraph", flat, page_number=pno)
            except Exception as e:
                c.warn("page_parse_failed", f"{type(e).__name__}: {e}", loc)
        if not c.elements and not c.warnings:
            c.warn("no_content", "PDF contains no extractable content")
        return title, meta
    finally:
        doc.close()
