# Ingestion Guide

Formats: PDF, DOCX, PPTX, TXT, MD, HTML, CSV, XLSX (legacy .doc/.ppt/.xls rejected with `UnsupportedFormatError`). Limit `ParsingConfig.max_file_bytes` (50 MB default).

| Format | Library | Preserves | Known gaps |
|---|---|---|---|
| PDF | PyMuPDF | page numbers, 2-column order, ruled tables, heading guess by font size, margin page-number removal | scanned pages → warning `scanned_page_no_text` (OCR optional, untested); table detection tested on a simple ruled table only |
| DOCX | python-docx | headings, lists, tables in body order, core properties | headers/footers, text boxes, footnotes ignored |
| PPTX | python-pptx | slide titles/text/tables/notes, slide numbers, grouped shapes | images/charts without text skipped |
| XLSX/CSV | openpyxl (read-only) / pandas | sheet names, header repeated in every 50-row block | first non-empty row assumed header; merged cells not detected |
| HTML | BeautifulSoup+lxml | heading hierarchy, tables, lists, links, meta | boilerplate = nav/header/footer/aside/form/script/style |
| MD/TXT | built-in | headings, code fences, tables, lists, front matter | |

Warnings (never silent): `encoding_fallback, no_content, empty_page, scanned_page_no_text, ocr_failed, table_extraction_failed, page_parse_failed, empty_sheet, untitled_slide, unclosed_code_fence, unclosed_front_matter, unnamed_columns`.

## Status lifecycle
`parsed → chunked → embedded → indexed`, or `failed` (error recorded, partial new version removed, previous version kept).
Re-upload same bytes → skipped. Changed bytes → version+1. `force=True` re-embeds/re-upserts same version.

## Chunking
Default `structure_aware`: heading-driven parents; slides/sheets never merge; tables/code atomic (oversize tables split by rows, header repeated); sentence splitting with token overlap. `recursive` and `token` exist as comparison baselines. Defaults (parent 600–1200, child 350, overlap 40 tokens) are **untuned**; token counts are regex-approximate unless you pass `token_counter`.
Known behaviour: a child may span a heading boundary if the section is short.

## Memory
Whole file is read into memory (`bytes`) and parsed in a worker thread. PDF pages are processed one at a time; XLSX uses read-only streaming; CSV is loaded by pandas fully. Very large CSV/PDF streaming is not implemented.
