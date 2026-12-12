import pytest

from app.rag.chunking import chunk_document
from app.rag.config import ChunkingConfig
from app.rag.models import DocumentMetadata, ParsedDocument, ParsedElement
from app.rag.parsing import parse_document
from app.rag.tokens import count_tokens

META = DocumentMetadata(tenant_id="t1", subject="bio", topic="cells")
CFG = ChunkingConfig(parent_min_tokens=100, parent_max_tokens=400, child_max_tokens=100, child_overlap_tokens=15)


def sents(n, tag="S"):
    return " ".join(f"{tag} sentence {i} about cells and energy." for i in range(n))


def md_doc():
    t = "| a | b |\n|---|---|\n" + "\n".join(f"| {i} | v{i} |" for i in range(80))
    return parse_document(f"# A\n\n{sents(60,'A')}\n\n## A1\n\n{t}\n\n# B\n\nShort B text.\n".encode(), "d.md")


def test_children_respect_max_and_parents_link():
    parents, children = chunk_document(md_doc(), META, CFG)
    assert all(c.token_count <= CFG.child_max_tokens for c in children)
    pid = {p.chunk_id: p for p in parents}
    assert all(c.parent_id in pid and c.chunk_id in pid[c.parent_id].child_ids for c in children)
    assert sum(len(p.child_ids) for p in parents) == len(children)
    assert all(p.child_ids for p in parents)


def test_metadata_preserved():
    parents, children = chunk_document(md_doc(), META, CFG)
    for c in children:
        assert c.tenant_id == "t1" and c.subject == "bio" and c.topic == "cells" and c.source_name == "d.md"
        assert c.heading_path and c.metadata["context_prefix"] == " > ".join(c.heading_path)


def test_table_split_repeats_header_and_never_mixes_text():
    _, children = chunk_document(md_doc(), META, CFG)
    tables = [c for c in children if c.content_type == "table"]
    assert len(tables) > 1
    assert all("| a | b |\n|---|---|" in c.content for c in tables)  # header repeated in every block
    assert all("sentence" not in c.content for c in tables)
    rows = [l for c in tables for l in c.content.split("\n") if l.startswith("| ") and l != "| a | b |"]
    assert len(rows) == 80 and len(set(rows)) == 80  # no row lost or duplicated


def test_small_table_atomic():
    d = parse_document(b"# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n", "t.md")
    _, ch = chunk_document(d, META, CFG)
    assert len(ch) == 1 and ch[0].content_type in ("table", "mixed") and "| 3 | 4 |" in ch[0].content


def test_code_block_not_split_when_it_fits():
    code = "\n".join(f"x{i} = {i}" for i in range(10))
    d = parse_document(f"# C\n\nIntro.\n\n```py\n{code}\n```\n".encode(), "c.md")
    _, ch = chunk_document(d, META, CFG)
    assert any(c.content_type == "code" and code in c.content for c in ch)
    assert not any(c.content_type == "mixed" for c in ch)  # no overlap text glued onto code


def test_deterministic_ids_and_version_changes_ids():
    a = chunk_document(md_doc(), META, CFG)[1]; b = chunk_document(md_doc(), META, CFG)[1]
    assert [c.chunk_id for c in a] == [c.chunk_id for c in b]
    v2 = chunk_document(md_doc(), DocumentMetadata(tenant_id="t1", version=2), CFG)[1]
    assert not {c.chunk_id for c in a} & {c.chunk_id for c in v2}


def test_overlap_between_adjacent_children():
    d = parse_document(f"# A\n\n{sents(60)}\n\nSecond paragraph here. Another sentence follows.\n".encode(), "o.md")
    cfg = ChunkingConfig(parent_max_tokens=2000, parent_min_tokens=1000, child_max_tokens=100, child_overlap_tokens=20)
    _, ch = chunk_document(d, META, cfg)
    assert len(ch) >= 3
    last = lambda c: c.content.rstrip().split(". ")[-1]
    assert sum(1 for a, b in zip(ch, ch[1:]) if last(a) in b.content) >= 3
    assert all(c.token_count <= 100 for c in ch)
    ch0 = chunk_document(d, META, ChunkingConfig(parent_max_tokens=2000, parent_min_tokens=1000, child_max_tokens=100, child_overlap_tokens=0))[1]
    assert not any(last(a) in b.content for a, b in zip(ch0, ch0[1:]))


def test_heading_boundaries_split_parents():
    d = parse_document(f"# A\n\n{sents(30,'A')}\n\n# B\n\n{sents(30,'B')}\n".encode(), "h.md")
    parents, _ = chunk_document(d, META, ChunkingConfig(parent_min_tokens=50, parent_max_tokens=3000, child_max_tokens=100))
    assert len(parents) == 2 and parents[0].heading_path == ["A"] and parents[1].heading_path == ["B"]


def test_slides_and_sheets_never_merge():
    els = [ParsedElement(element_type="paragraph", content="Slide one text.", slide_number=1, heading_path=["One"]),
           ParsedElement(element_type="paragraph", content="Slide two text.", slide_number=2, heading_path=["Two"])]
    doc = ParsedDocument(document_id="d", source_name="s.pptx", source_type="pptx", elements=els)
    parents, children = chunk_document(doc, META, CFG)
    assert [p.slide_number for p in parents] == [1, 2] and [c.slide_number for c in children] == [1, 2]


def test_pdf_page_range_tracked():
    els = [ParsedElement(element_type="paragraph", content=sents(3), page_number=p, heading_path=["H"]) for p in (4, 5)]
    doc = ParsedDocument(document_id="d", source_name="a.pdf", source_type="pdf", elements=els)
    parents, _ = chunk_document(doc, META, ChunkingConfig(parent_min_tokens=500, parent_max_tokens=2000, child_max_tokens=500))
    assert (parents[0].page_start, parents[0].page_end) == (4, 5)


@pytest.mark.parametrize("strategy", ["recursive", "token"])
def test_baseline_strategies_cover_all_text(strategy):
    d = md_doc()
    _, ch = chunk_document(d, META, ChunkingConfig(strategy=strategy, parent_max_tokens=400, parent_min_tokens=100, child_max_tokens=100, child_overlap_tokens=10))
    assert ch and max(c.token_count for c in ch) <= 100 + 5  # heading prefix may add a few tokens
    joined = " ".join(c.content for c in ch)
    assert "A sentence 59" in joined and "Short B text." in joined


def test_empty_content_yields_no_chunks():
    doc = ParsedDocument(document_id="d", source_name="a.txt", source_type="txt", elements=[])
    assert chunk_document(doc, META, CFG) == ([], [])


def test_custom_token_counter_used():
    d = parse_document(f"# A\n\n{sents(20)}\n".encode(), "x.md")
    _, ch = chunk_document(d, META, ChunkingConfig(child_max_tokens=50, parent_max_tokens=500, parent_min_tokens=100), token_counter=lambda s: len(s) // 4)
    assert all(c.token_count == len(c.content) // 4 for c in ch)
