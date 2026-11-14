"""Diagram parsing for Lucidchart exports.

Lucid exports a flowchart as a CSV of shapes and a second set of rows that
describe the connecting lines. Embedding that CSV verbatim retrieves nothing,
because a row reads ``20,Line,,1,,,2,3,None,Arrow,,,,``. So the parser rebuilds
the graph - ``Terminator "User opens app.vwo.com/#/login" -> Process "Enter
email..."`` - and embeds the sentence instead of the spreadsheet.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from ..chunkers import window_text
from ..config import Settings
from ..schema import Chunk
from .common import base_metadata, prepare
from .prose import parse as parse_prose

_ROW_TYPES = {"terminator", "process", "decision", "line", "page", "data", "document", "note"}


def handles(suffix: str) -> bool:
    return suffix.lower() in {".csv", ".json", ".txt", ".mm", ".md"}


def parse(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        chunks = _parse_lucid_csv(path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings)
        if chunks:
            return chunks
    elif suffix == ".json":
        chunks = _parse_json(path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings)
        if chunks:
            return chunks

    text = prepare(path.read_text(encoding="utf-8", errors="replace"))
    if not text:
        return []
    size, overlap = settings.chunk_window("diagram")
    title = path.stem.replace("_", " ")
    chunks = []
    for window in window_text(text, size, overlap):
        chunks.append(
            Chunk(
                text=f"Diagram: {title}\n---\n{window.text}",
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=doc_id,
                    doc_title=title,
                    text=text,
                    chunk_index=len(chunks),
                ),
            )
        )
    return chunks


def _parse_lucid_csv(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    try:
        rows = list(csv.DictReader(path.read_text(encoding="utf-8", errors="replace").splitlines()))
    except (csv.Error, UnicodeDecodeError):
        return []
    if not rows or not {"Id", "Name"} <= set(rows[0].keys()):
        return []

    nodes: dict[str, str] = {}
    node_ids: list[str] = []
    edges: list[str] = []
    diagram_name = path.stem

    for row in rows:
        node_id = (row.get("Id") or "").strip()
        shape = (row.get("Name") or "").strip()
        shape_key = shape.lower()
        text_bits = [
            (row.get(key) or "").strip()
            for key in ("Text Area 1", "Text Area 2", "Comments")
        ]
        label = " ".join(bit for bit in text_bits if bit) or (row.get("Comments") or "").strip()

        if shape_key == "page":
            diagram_name = label or diagram_name
            continue
        if shape_key == "line":
            source = nodes.get((row.get("Line Source") or "").strip(), row.get("Line Source") or "")
            target = nodes.get((row.get("Line Destination") or "").strip(), row.get("Line Destination") or "")
            condition = (row.get("Status") or "").strip()
            if condition.lower() in {"", "none"}:
                condition = (row.get("Source Arrow") or "").strip()
            suffix = f" [{condition}]" if condition and condition.lower() not in {"none", "arrow"} else ""
            edges.append(f"- {source} -> {target}{suffix}")
            continue

        if shape_key in _ROW_TYPES or shape:
            description = f"{shape_key} \"{label}\"" if label else shape_key
            nodes[node_id] = f"{shape_key} \"{label}\"" if label else shape
            node_ids.append(f"- [{node_id}] {description}")

    if not node_ids and not edges:
        return []

    parts = [f"Flowchart: {diagram_name}", "", "Nodes:"]
    parts.extend(node_ids)
    if edges:
        parts.extend(["", "Connections:"])
        parts.extend(edges)
    text = "\n".join(parts)

    size, overlap = settings.chunk_window("diagram")
    title = diagram_name or path.stem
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
                    diagram_name=title,
                    node_count=len(node_ids),
                    edge_count=len(edges),
                    chunk_index=len(chunks),
                ),
            )
        )
    return chunks


def _parse_json(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return []

    lines: list[str] = []

    def walk(node: object, depth: int = 0) -> None:
        pad = "  " * depth
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, dict | list):
                    lines.append(f"{pad}{key}:")
                    walk(value, depth + 1)
                elif value not in (None, "", []):
                    lines.append(f"{pad}{key}: {value}")
        elif isinstance(node, list):
            for item in node:
                walk(item, depth)

    walk(payload)
    text = prepare("\n".join(lines))
    if not text:
        return []

    title = path.stem.replace("_", " ")
    size, overlap = settings.chunk_window("diagram")
    chunks: list[Chunk] = []
    for window in window_text(text, size, overlap):
        chunks.append(
            Chunk(
                text=f"Diagram: {title}\n---\n{window.text}",
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=doc_id,
                    doc_title=title,
                    chunk_index=len(chunks),
                ),
            )
        )
    return chunks
