"""parse_document(): validation, format dispatch, error wrapping."""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from ..config import ParsingConfig
from ..errors import ParsingError, RagError, UnsupportedFormatError, ValidationError_
from ..models import ParsedDocument, SourceType
from .base import Collector

EXT_MAP: dict[str, SourceType] = {
    ".pdf": "pdf", ".docx": "docx", ".pptx": "pptx", ".txt": "txt", ".md": "md", ".markdown": "md",
    ".html": "html", ".htm": "html", ".csv": "csv", ".xlsx": "xlsx",
}
_NAMESPACE = uuid.UUID("c06e8e7a-0000-4000-8000-0000c0face02")  # COGNEXA RAG


def detect_type(filename: str) -> SourceType:
    ext = Path(filename).suffix.lower()
    if ext in (".doc", ".ppt", ".xls"):
        raise UnsupportedFormatError(f"Legacy binary Office format '{ext}' unsupported; convert to docx/pptx/xlsx")
    if ext not in EXT_MAP:
        raise UnsupportedFormatError(f"Unsupported file type '{ext}'. Supported: {sorted(EXT_MAP)}")
    return EXT_MAP[ext]


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode(data: bytes, c: Collector) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        c.warn("encoding_fallback", "Not valid UTF-8; decoded as cp1252 with replacement")
        return data.decode("cp1252", errors="replace")


def parse_document(data: bytes, filename: str, document_id: str | None = None,
                   config: ParsingConfig | None = None) -> ParsedDocument:
    cfg = config or ParsingConfig()
    if not data:
        raise ValidationError_(f"'{filename}' is empty")
    if len(data) > cfg.max_file_bytes:
        raise ValidationError_(f"'{filename}' is {len(data)} bytes; limit is {cfg.max_file_bytes}")
    stype = detect_type(filename)
    digest = content_hash(data)
    c = Collector()
    try:
        if stype == "pdf":
            from .pdf import parse_pdf; title, meta = parse_pdf(data, c, cfg)
        elif stype == "docx":
            from .docx import parse_docx; title, meta = parse_docx(data, c)
        elif stype == "pptx":
            from .pptx import parse_pptx; title, meta = parse_pptx(data, c)
        elif stype == "csv":
            from .tabular import parse_csv; title, meta = parse_csv(data, c, cfg, Path(filename).stem)
        elif stype == "xlsx":
            from .tabular import parse_xlsx; title, meta = parse_xlsx(data, c, cfg)
        elif stype == "html":
            from .html import parse_html; title, meta = parse_html(_decode(data, c), c, cfg)
        elif stype == "md":
            from .text import parse_markdown; title, meta = parse_markdown(_decode(data, c), c)
        else:
            from .text import parse_txt; title, meta = parse_txt(_decode(data, c), c)
    except RagError:
        raise
    except Exception as e:
        raise ParsingError(f"Failed to parse '{filename}' as {stype}: {type(e).__name__}: {e}") from e
    return ParsedDocument(
        document_id=document_id or str(uuid.uuid5(_NAMESPACE, digest)),
        source_name=filename, source_type=stype, title=title or Path(filename).stem,
        elements=c.elements, metadata={**meta, "content_hash": digest}, extraction_warnings=c.warnings)
