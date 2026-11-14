"""PDF text extraction and overlapping-window chunking.

The chunking step is deliberately explicit rather than delegated to a
framework, so the UI can show exactly how the document was sliced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

_SPACES = re.compile(r"[ \t\u00a0]+")
_BLANK_LINES = re.compile(r"\n{3,}")

# Tried in order; the first boundary found inside the tail of the window wins.
_BOUNDARIES = ("\n\n", ".\n", ". ", "! ", "? ", "\n", " ")


@dataclass
class Page:
    number: int
    text: str


@dataclass
class Chunk:
    index: int
    text: str
    page: int
    start: int
    end: int

    @property
    def chars(self) -> int:
        return len(self.text)

    def preview(self, limit: int = 180) -> str:
        flat = " ".join(self.text.split())
        if len(flat) <= limit:
            return flat
        return flat[: limit - 3].rstrip() + "..."


def _clean(raw: str) -> str:
    """Normalise whitespace so chunk sizes are comparable."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "")
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def extract_pages(pdf_path: Path) -> list[Page]:
    reader = PdfReader(str(pdf_path))
    pages: list[Page] = []
    for number, page in enumerate(reader.pages, start=1):
        pages.append(Page(number=number, text=_clean(page.extract_text() or "")))
    return pages


def _cut_point(text: str, start: int, hard_end: int, min_len: int) -> int:
    """Find a natural boundary at or before ``hard_end``, never before ``min_len``."""
    earliest = min(start + min_len, hard_end)
    for marker in _BOUNDARIES:
        found = text.rfind(marker, earliest, hard_end)
        if found != -1:
            return found + len(marker)
    return hard_end


def build_chunks(
    pages: list[Page],
    chunk_size: int = 800,
    overlap: int = 120,
) -> list[Chunk]:
    """Slide a window over the whole document, remembering which page each slice started on."""
    if not pages:
        return []

    parts: list[str] = []
    page_starts: list[tuple[int, int]] = []
    position = 0
    for page in pages:
        page_starts.append((position, page.number))
        parts.append(page.text)
        position += len(page.text) + 1  # +1 for the joining newline

    text = "\n".join(parts)
    total = len(text)

    if overlap >= chunk_size:
        overlap = max(0, chunk_size // 4)
    stride = max(1, chunk_size - overlap)
    min_len = max(1, chunk_size // 2)

    def page_at(index: int) -> int:
        current = page_starts[0][1]
        for offset, number in page_starts:
            if offset <= index:
                current = number
            else:
                break
        return current

    chunks: list[Chunk] = []
    start = 0
    while start < total:
        hard_end = min(start + chunk_size, total)
        end = hard_end if hard_end == total else _cut_point(text, start, hard_end, min_len)
        body = text[start:end].strip()
        if body:
            chunks.append(
                Chunk(index=len(chunks), text=body, page=page_at(start), start=start, end=end)
            )
        if end >= total:
            break
        previous = start
        # Guarantee forward progress even when a cut lands close to ``start``.
        start = max(end - overlap, previous + 1)

    return chunks


def document_text(chunks: list[Chunk]) -> str:
    return "\n\n".join(chunk.text for chunk in chunks)
