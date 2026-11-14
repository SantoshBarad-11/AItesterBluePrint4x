"""Prose parsers: markdown, plain text and PDF.

Markdown is split on headings so a chunk never straddles two sections, and PDFs
are stripped of repeated page furniture before windowing so the token budget is
spent on content rather than on the page footer repeated 40 times.
"""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from ..chunkers import markdown_sections, window_text
from ..config import Settings
from ..normalize import dehyphenate, is_page_furniture
from ..schema import Chunk
from .common import base_metadata, prepare

_HEADER_LINE = re.compile(r"^(#\s+)?(.+?)\n={3,}", re.MULTILINE)


def parse(path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings) -> list[Chunk]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings)
    return _parse_markdown_like(path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings)


def _parse_markdown_like(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    text = prepare(raw)
    if not text:
        return []
    size, overlap = settings.chunk_window("docs")
    title = _title_from(text, path)

    chunks: list[Chunk] = []
    sections = markdown_sections(text) if path.suffix.lower() in {".md", ".markdown"} else [("", text)]
    for section, body in sections:
        for window in window_text(body, size, overlap):
            chunks.append(
                Chunk(
                    text=window.text,
                    metadata=base_metadata(
                        source_type=source_type,
                        source_name=source_name,
                        doc_id=doc_id,
                        doc_title=title,
                        text=text,
                        section=section,
                        chunk_index=len(chunks),
                    ),
                )
            )
    return chunks


def _title_from(text: str, path: Path) -> str:
    match = _HEADER_LINE.match(text)
    if match:
        return match.group(2).strip()
    first = next((line.strip("# ").strip() for line in text.split("\n") if line.startswith("#")), "")
    return first or path.stem.replace("_", " ")


def _parse_pdf(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        pages.append(prepare(page.extract_text() or ""))
    if not any(pages):
        return []

    furniture = _repeated_lines(pages)
    parts: list[str] = []
    page_starts: list[tuple[int, int]] = []
    position = 0
    for number, page_text in enumerate(pages, start=1):
        kept = [
            line
            for line in page_text.split("\n")
            if line.strip() not in furniture and not is_page_furniture(line)
        ]
        body = _reflow(dehyphenate("\n".join(kept).strip()))
        page_starts.append((position, number))
        parts.append(body)
        position += len(body) + 1

    text = "\n".join(parts)
    if not text.strip():
        return []

    size, overlap = settings.chunk_window("pdf")
    title = path.stem
    first_line = next((line.strip() for line in text.split("\n") if line.strip()), "")
    if 3 < len(first_line) < 120:
        title = first_line

    chunks: list[Chunk] = []
    for window in window_text(text, size, overlap):
        chunks.append(
            Chunk(
                text=window.text,
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=doc_id,
                    doc_title=title,
                    text=text,
                    page=_page_at(page_starts, window.start),
                    chunk_index=len(chunks),
                ),
            )
        )
    return chunks


def _reflow(text: str) -> str:
    """Rebuild paragraphs when a PDF puts one word on every line.

    Some generators emit ``Product\\n\\nRequirements\\n\\nDocument``. Left alone, the
    chunker treats every one of those newlines as paragraph furniture, the window
    cuts mid-phrase, and the embedded text reads like shattered words.

    The trigger is deliberately narrow - it only fires when *most* lines hold a
    single word - because for a normal PDF the newlines carry real structure
    (headings, bullets) that must survive.
    """
    lines = text.split("\n")
    non_blank = [line.strip() for line in lines if line.strip()]
    if len(non_blank) < 6:
        return text
    single_word = sum(1 for line in non_blank if len(line.split()) <= 1)
    if single_word / len(non_blank) < 0.5:
        return text

    paragraphs: list[str] = []
    buffer = ""
    for fragment in non_blank:
        buffer = f"{buffer} {fragment}".strip()
        if len(buffer) >= 250 and buffer.endswith((".", ":", "?", "!")):
            paragraphs.append(buffer)
            buffer = ""
    if buffer:
        paragraphs.append(buffer)
    return "\n\n".join(paragraphs)


def _repeated_lines(pages: list[str], min_ratio: float = 0.6) -> set[str]:
    """Lines that appear on most pages are headers/footers, not content."""
    if len(pages) < 4:
        return set()
    counts: dict[str, int] = {}
    for page in pages:
        for line in {line.strip() for line in page.split("\n") if line.strip()}:
            if len(line) <= 90:
                counts[line] = counts.get(line, 0) + 1
    threshold = max(3, int(len(pages) * min_ratio))
    return {line for line, count in counts.items() if count >= threshold}


def _page_at(page_starts: list[tuple[int, int]], index: int) -> int:
    current = page_starts[0][1] if page_starts else 0
    for offset, number in page_starts:
        if offset <= index:
            current = number
        else:
            break
    return current
