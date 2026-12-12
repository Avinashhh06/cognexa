"""HTML parser: strips boilerplate, keeps hierarchy, tables, links."""
from __future__ import annotations

from bs4 import BeautifulSoup, Tag

from ..config import ParsingConfig
from .base import Collector, render_table

_BLOCKS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table", "pre", "blockquote"]
_CONTAINERS = {"table", "ul", "ol", "pre", "blockquote"}


def _links(tag: Tag) -> list[dict]:
    return [{"text": a.get_text(" ", strip=True), "href": a["href"]} for a in tag.find_all("a", href=True)]


def parse_html(html: str, c: Collector, cfg: ParsingConfig) -> tuple[str | None, dict]:
    soup = BeautifulSoup(html, "lxml")
    meta: dict = {}
    for name in ("description", "author", "keywords"):
        t = soup.find("meta", attrs={"name": name})
        if t and t.get("content"):
            meta[name] = t["content"]
    canon = soup.find("link", rel="canonical")
    if canon and canon.get("href"):
        meta["canonical_url"] = canon["href"]
    title = soup.title.get_text(strip=True) if soup.title else None
    for tag in soup(list(cfg.html_strip_tags)):
        tag.decompose()
    root = soup.body or soup
    for el in root.find_all(_BLOCKS):
        if any(p.name in _CONTAINERS for p in el.parents):
            continue  # nested; handled by its container
        n = el.name
        if n[0] == "h" and n[1:].isdigit():
            c.heading(int(n[1]), el.get_text(" ", strip=True))
            if not title and int(n[1]) == 1:
                title = el.get_text(" ", strip=True)
        elif n in ("ul", "ol"):
            items = [li.get_text(" ", strip=True) for li in el.find_all("li")]
            c.add("list", "\n".join(f"- {i}" for i in items if i), {"links": _links(el)} if _links(el) else None)
        elif n == "table":
            rows = [[td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])] for tr in el.find_all("tr")]
            rows = [r for r in rows if any(r)]
            if rows:
                c.add("table", render_table(rows[0], rows[1:]), {"columns": rows[0], "n_rows": len(rows) - 1})
        elif n == "pre":
            c.add("code", el.get_text())
        else:
            lk = _links(el)
            c.add("paragraph", el.get_text(" ", strip=True), {"links": lk} if lk else None)
    if not c.elements:
        c.warn("no_content", "HTML contained no extractable content after boilerplate removal")
    return title, meta
