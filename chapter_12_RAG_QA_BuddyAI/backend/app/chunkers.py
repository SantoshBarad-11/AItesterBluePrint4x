"""Character-window chunking with natural boundary snapping.

Token budgets in ``config.CHUNK_PROFILES`` are converted to character windows
here. The window always tries to end on a natural boundary (paragraph, sentence,
newline) inside the tail of the window, so a chunk rarely ends mid-sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Tried in order; the first boundary found inside the tail of the window wins.
BOUNDARIES = ("\n\n", ".\n", ". ", "! ", "? ", ";\n", "\n", " ")

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")


@dataclass
class Window:
    text: str
    start: int
    end: int


def _cut_point(text: str, start: int, hard_end: int, min_len: int) -> int:
    earliest = min(start + min_len, hard_end)
    for marker in BOUNDARIES:
        found = text.rfind(marker, earliest, hard_end)
        if found != -1:
            return found + len(marker)
    return hard_end


def window_text(text: str, size: int, overlap: int = 0) -> list[Window]:
    """Slide a window over ``text`` and return the non-empty slices."""
    body = text.strip()
    if not body:
        return []
    if len(body) <= size:
        return [Window(text=body, start=0, end=len(body))]

    if overlap >= size:
        overlap = max(0, size // 4)
    min_len = max(1, size // 2)

    windows: list[Window] = []
    start = 0
    total = len(body)
    while start < total:
        hard_end = min(start + size, total)
        end = hard_end if hard_end == total else _cut_point(body, start, hard_end, min_len)
        piece = body[start:end].strip()
        if piece:
            windows.append(Window(text=piece, start=start, end=end))
        if end >= total:
            break
        start = max(end - overlap, start + 1)
    return windows


def markdown_sections(text: str) -> list[tuple[str, str]]:
    """Split markdown into ``(heading breadcrumb, body)`` pairs.

    A section inherits the heading path of its ancestors, so a chunk from a deep
    subsection still carries the context of the document structure above it.
    """
    lines = text.split("\n")
    sections: list[tuple[str, str]] = []
    stack: list[tuple[int, str]] = []
    buffer: list[str] = []
    crumb = ""

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            sections.append((crumb, body))

    for line in lines:
        match = _HEADING.match(line)
        if match:
            flush()
            buffer = []
            level = len(match.group(1))
            title = match.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            crumb = " > ".join(item[1] for item in stack)
        else:
            buffer.append(line)
    flush()

    if not sections:
        return [("", text.strip())] if text.strip() else []
    return [(crumb, body) for crumb, body in sections if body]


def paragraphs(text: str) -> list[str]:
    return [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
