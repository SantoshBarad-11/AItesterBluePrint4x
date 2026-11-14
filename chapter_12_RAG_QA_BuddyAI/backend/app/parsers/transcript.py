"""Meeting-note parsing for WebVTT/SRT transcripts and plain-text notes.

Transcripts are chunked on speaker turns, never mid-sentence, because an answer
about "who said the regression was green" is useless if the chunk cuts the
speaker off. Timestamps are moved into metadata so they can be cited but do not
waste embedding space.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..config import Settings
from ..schema import Chunk
from .common import base_metadata, prepare
from .prose import parse as parse_prose

_CUE_TIME = re.compile(
    r"(?P<start>\d{1,2}:\d{2}:\d{2}[.,]\d{3})\s*-->\s*(?P<end>\d{1,2}:\d{2}:\d{2}[.,]\d{3})"
)
_SPEAKER = re.compile(r"^<v\s+([^>]+)>\s*(.*)$")
_CUE_INDEX = re.compile(r"^\d+$")


def handles(suffix: str) -> bool:
    return suffix.lower() in {".vtt", ".srt"}


def parse(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    if not handles(path.suffix):
        return parse_prose(
            path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings
        )

    cues = _cues(prepare(path.read_text(encoding="utf-8", errors="replace")))
    if not cues:
        return parse_prose(
            path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings
        )

    size, overlap = settings.chunk_window("transcript")
    title = path.stem.replace("_", " ")
    chunks: list[Chunk] = []
    buffer: list[tuple[str, str, str, str]] = []

    def flush() -> None:
        if not buffer:
            return
        text = "\n".join(f"{speaker}: {body}" if speaker else body for _, _, speaker, body in buffer)
        chunks.append(
            Chunk(
                text=f"Meeting: {title}\n---\n{text}",
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=doc_id,
                    doc_title=title,
                    start_time=buffer[0][0],
                    end_time=buffer[-1][1],
                    speakers=sorted({speaker for _, _, speaker, _ in buffer if speaker}),
                    chunk_index=len(chunks),
                ),
            )
        )

    for cue in cues:
        buffer.append(cue)
        length = sum(len(item[3]) for item in buffer)
        if length >= size:
            flush()
            # Keep the tail turns so a question spanning the boundary still matches.
            carry: list[tuple[str, str, str, str]] = []
            carried = 0
            for item in reversed(buffer):
                if carried + len(item[3]) > overlap:
                    break
                carry.insert(0, item)
                carried += len(item[3])
            buffer = carry
    flush()
    return chunks


def _cues(text: str) -> list[tuple[str, str, str, str]]:
    """Return ``(start, end, speaker, text)`` for every subtitle cue."""
    cues: list[tuple[str, str, str, str]] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        timing_index = next((i for i, line in enumerate(lines) if _CUE_TIME.search(line)), None)
        if timing_index is None:
            continue
        timing = _CUE_TIME.search(lines[timing_index])
        body_lines = [line for line in lines[timing_index + 1 :] if not _CUE_INDEX.match(line.strip())]
        speaker = ""
        for index, line in enumerate(body_lines):
            match = _SPEAKER.match(line.strip())
            if match:
                speaker = match.group(1).strip()
                body_lines[index] = match.group(2)
        body = " ".join(line.strip() for line in body_lines).strip()
        if body:
            cues.append((timing.group("start"), timing.group("end"), speaker, body))
    return cues
