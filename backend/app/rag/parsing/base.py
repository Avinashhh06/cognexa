"""Shared parsing helpers."""
from __future__ import annotations

from typing import Any, Sequence

from ..models import ElementType, ExtractionWarning, ParsedElement


class HeadingTracker:
    def __init__(self) -> None:
        self._stack: list[tuple[int, str]] = []

    def push(self, level: int, text: str) -> None:
        while self._stack and self._stack[-1][0] >= level:
            self._stack.pop()
        self._stack.append((level, text))

    @property
    def path(self) -> list[str]:
        return [t for _, t in self._stack]


class Collector:
    """Accumulates elements + warnings for one document."""

    def __init__(self) -> None:
        self.tracker = HeadingTracker()
        self.elements: list[ParsedElement] = []
        self.warnings: list[ExtractionWarning] = []

    def warn(self, code: str, message: str, location: str | None = None) -> None:
        self.warnings.append(ExtractionWarning(code=code, message=message, location=location))

    def heading(self, level: int, text: str, **loc: Any) -> None:
        text = text.strip()
        if not text:
            return
        self.tracker.push(level, text)
        self.elements.append(ParsedElement(
            element_type="heading", content=text, heading_path=self.tracker.path,
            section_heading=text, metadata={"level": level}, **loc))

    def add(self, etype: ElementType, content: str, metadata: dict[str, Any] | None = None, **loc: Any) -> None:
        content = content.strip()
        if not content:
            return
        path = self.tracker.path
        self.elements.append(ParsedElement(
            element_type=etype, content=content, heading_path=path,
            section_heading=path[-1] if path else None, metadata=metadata or {}, **loc))


def render_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Markdown pipe table. Keeps header + row relationships intact."""
    esc = lambda c: str(c).replace("|", "\\|").replace("\n", " ").strip()
    lines = ["| " + " | ".join(esc(h) for h in header) + " |",
             "| " + " | ".join("---" for _ in header) + " |"]
    for r in rows:
        cells = list(r) + [""] * (len(header) - len(r))
        lines.append("| " + " | ".join(esc(c) for c in cells[: len(header)]) + " |")
    return "\n".join(lines)
