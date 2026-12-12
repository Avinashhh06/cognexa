import io

import pymupdf
import pytest

from app.rag.errors import ParsingError, UnsupportedFormatError, ValidationError_
from app.rag.parsing import parse_document


def kinds(d):
    return [e.element_type for e in d.elements]


def test_txt_paragraphs_and_hash():
    d = parse_document(b"First para\nwrapped.\n\nSecond para.", "a.txt")
    assert [e.content for e in d.elements] == ["First para wrapped.", "Second para."]
    assert len(d.metadata["content_hash"]) == 64 and d.source_type == "txt"


def test_txt_cp1252_fallback_warns():
    d = parse_document("caf\xe9 au lait".encode("cp1252"), "a.txt")
    assert any(w.code == "encoding_fallback" for w in d.extraction_warnings)


def test_markdown_structure():
    md = "---\ntitle: Bio 101\n---\n# Cells\n\ntext\n\n## Organelles\n\n- a\n- b\n\n```py\nx=1\n```\n\n| h1 | h2 |\n|---|---|\n| 1 | 2 |\n"
    d = parse_document(md.encode(), "b.md")
    assert d.title == "Bio 101"
    assert kinds(d) == ["heading", "paragraph", "heading", "list", "code", "table"]
    assert d.elements[3].heading_path == ["Cells", "Organelles"]


def test_markdown_unclosed_fence_warns():
    d = parse_document(b"# T\n\n```\ncode", "b.md")
    assert any(w.code == "unclosed_code_fence" for w in d.extraction_warnings)


def test_html_strips_boilerplate_keeps_links_tables():
    html = b"""<html><head><title>T</title></head><body><nav>MENU</nav><h1>Main</h1><p>See <a href='http://x.org'>x</a>.</p>
    <ul><li>one</li><li>two</li></ul><table><tr><th>a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr></table>
    <footer>FOOT</footer><script>bad()</script></body></html>"""
    d = parse_document(html, "p.html")
    text = " ".join(e.content for e in d.elements)
    assert "MENU" not in text and "FOOT" not in text and "bad()" not in text
    assert d.elements[1].metadata["links"][0]["href"] == "http://x.org"
    assert kinds(d) == ["heading", "paragraph", "list", "table"]


def test_csv_blocks_keep_header():
    rows = "name,score\n" + "\n".join(f"s{i},{i}" for i in range(120))
    d = parse_document(rows.encode(), "g.csv")
    assert len(d.elements) == 3 and all(e.content.startswith("| name | score |") for e in d.elements)
    assert d.elements[1].metadata["row_start"] == 51


def test_csv_empty_raises_and_header_only_warns():
    with pytest.raises(ValidationError_):
        parse_document(b"", "g.csv")
    d = parse_document(b"a,b\n", "g.csv")
    assert d.elements == [] or d.extraction_warnings


def test_xlsx_sheet_names():
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Grades"
    ws.append(["name", "score"]); ws.append(["ann", 90])
    ws2 = wb.create_sheet("Empty")
    ws3 = wb.create_sheet("Other"); ws3.append(["k"]); ws3.append(["v"])
    buf = io.BytesIO(); wb.save(buf)
    d = parse_document(buf.getvalue(), "w.xlsx")
    assert [e.sheet_name for e in d.elements] == ["Grades", "Other"]
    assert "| ann | 90 |" in d.elements[0].content
    assert any(w.code == "empty_sheet" and w.location == "sheet Empty" for w in d.extraction_warnings)


def test_docx_headings_lists_tables_order():
    from docx import Document
    doc = Document(); doc.core_properties.title = "Doc Title"
    doc.add_heading("Chapter", 1); doc.add_paragraph("Body text.")
    doc.add_heading("Sub", 2)
    doc.add_paragraph("item1", style="List Bullet"); doc.add_paragraph("item2", style="List Bullet")
    t = doc.add_table(rows=2, cols=2); t.cell(0, 0).text = "a"; t.cell(0, 1).text = "b"; t.cell(1, 0).text = "1"; t.cell(1, 1).text = "2"
    doc.add_paragraph("After table.")
    buf = io.BytesIO(); doc.save(buf)
    d = parse_document(buf.getvalue(), "d.docx")
    assert d.title == "Doc Title"
    assert kinds(d) == ["heading", "paragraph", "heading", "list", "table", "paragraph"]
    assert d.elements[3].content == "- item1\n- item2" and d.elements[4].heading_path == ["Chapter", "Sub"]


def test_pptx_titles_notes_tables_slide_numbers():
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[1])
    s1.shapes.title.text = "Intro"; s1.placeholders[1].text = "Bullet text"
    s1.notes_slide.notes_text_frame.text = "Say hello"
    s2 = prs.slides.add_slide(prs.slide_layouts[5]); s2.shapes.title.text = "Data"
    tb = s2.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
    for r, row in enumerate([["a", "b"], ["1", "2"]]):
        for c, v in enumerate(row): tb.cell(r, c).text = v
    buf = io.BytesIO(); prs.save(buf)
    d = parse_document(buf.getvalue(), "s.pptx")
    by = [(e.element_type, e.slide_number) for e in d.elements]
    assert by == [("heading", 1), ("paragraph", 1), ("notes", 1), ("heading", 2), ("table", 2)]
    assert d.elements[2].content == "Say hello" and d.elements[4].heading_path == ["Data"]


def _pdf(build):
    doc = pymupdf.open(); build(doc); data = doc.tobytes(); doc.close(); return data


def test_pdf_pages_headings_and_page_numbers():
    def build(doc):
        for n in (1, 2):
            p = doc.new_page()
            p.insert_text((72, 90), f"Chapter {n}", fontsize=24)
            p.insert_textbox(pymupdf.Rect(72, 120, 520, 400), "Body text sentence. " * 30, fontsize=11)
    d = parse_document(_pdf(build), "p.pdf")
    heads = [(e.content, e.page_number) for e in d.elements if e.element_type == "heading"]
    assert heads == [("Chapter 1", 1), ("Chapter 2", 2)]
    assert all(e.page_number in (1, 2) for e in d.elements)


def test_pdf_two_columns_reading_order():
    def build(doc):
        p = doc.new_page()
        for i in range(3):
            p.insert_textbox(pymupdf.Rect(50, 80 + i * 100, 280, 150 + i * 100), f"LEFT{i} " + "alpha " * 15, fontsize=10)
            p.insert_textbox(pymupdf.Rect(320, 80 + i * 100, 550, 150 + i * 100), f"RIGHT{i} " + "beta " * 15, fontsize=10)
    d = parse_document(_pdf(build), "c.pdf")
    order = [e.content.split()[0] for e in d.elements if e.element_type != "heading" or True]
    assert order == ["LEFT0", "LEFT1", "LEFT2", "RIGHT0", "RIGHT1", "RIGHT2"]


def test_pdf_table_extracted():
    def build(doc):
        p = doc.new_page()
        x0, y0, cw, rh = 72, 100, 100, 24
        for r in range(3):
            for c in range(2):
                rect = pymupdf.Rect(x0 + c * cw, y0 + r * rh, x0 + (c + 1) * cw, y0 + (r + 1) * rh)
                p.draw_rect(rect, color=(0, 0, 0), width=0.8)
                p.insert_text((rect.x0 + 4, rect.y0 + 16), [["Name", "Score"], ["Ann", "90"], ["Bob", "85"]][r][c], fontsize=10)
    d = parse_document(_pdf(build), "t.pdf")
    tabs = [e for e in d.elements if e.element_type == "table"]
    assert tabs and "| Ann | 90 |" in tabs[0].content and tabs[0].page_number == 1


def test_pdf_scanned_page_warns_not_silent():
    def build(doc):
        p = doc.new_page()
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False); pix.clear_with(200)
        p.insert_image(pymupdf.Rect(50, 50, 300, 300), pixmap=pix)
    d = parse_document(_pdf(build), "s.pdf")
    assert any(w.code == "scanned_page_no_text" and w.location == "page 1" for w in d.extraction_warnings)


def test_corrupt_and_unsupported():
    with pytest.raises(ParsingError):
        parse_document(b"not a pdf", "x.pdf")
    with pytest.raises(ParsingError):
        parse_document(b"not a zip", "x.docx")
    with pytest.raises(UnsupportedFormatError):
        parse_document(b"x", "x.doc")
    with pytest.raises(UnsupportedFormatError):
        parse_document(b"x", "x.exe")


def test_size_limit():
    from app.rag.config import ParsingConfig
    with pytest.raises(ValidationError_):
        parse_document(b"abcdef", "a.txt", config=ParsingConfig(max_file_bytes=3))


def test_document_id_stable_and_overridable():
    a = parse_document(b"same", "a.txt"); b = parse_document(b"same", "b.txt")
    assert a.document_id == b.document_id
    assert parse_document(b"same", "a.txt", document_id="pg-1").document_id == "pg-1"
