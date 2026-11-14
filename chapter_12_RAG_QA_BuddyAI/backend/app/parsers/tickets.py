"""JIRA ticket parser.

The exports in ``Data/01_JIRA_Tickets`` are the markdown dumps Jira produces when
you print an issue to PDF/markdown, so the parser reads that layout directly:

    [QAB-102] Summary text   Created: 08/Apr/26   Updated: 10/Apr/26
    Status:\tIn Progress
    ...
     Description
    <body>
    Comments
    Comment by Pramod [ 09/Apr/26 ]
    <comment>

Each ticket becomes at most two chunks - the ticket itself and its comment
thread - because a ticket is already the natural unit of an answer. Splitting it
further is what makes RAG answers cite half a bug report.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..config import Settings
from ..schema import Chunk
from .common import base_metadata, prepare
from .prose import parse as parse_prose

_HEADER = re.compile(
    r"^\[(?P<key>[A-Z][A-Z0-9]*-\d+)\]\s*(?P<summary>.+?)\s+Created:\s*(?P<created>\S+)\s+Updated:\s*(?P<updated>.+?)\s*$",
    re.MULTILINE,
)
_FIELD_PAIR = re.compile(r"([A-Za-z][A-Za-z /]{1,30}?):\s*([^\t]*)")
_COMMENT = re.compile(r"^Comment by\s+(?P<author>.+?)\s*\[\s*(?P<date>[^\]]+?)\s*\]\s*$", re.MULTILINE)
_DESCRIPTION = re.compile(r"^\s*Description\s*$", re.MULTILINE)
_STOP = re.compile(r"^\s*(Comments\s*$|Generated at )", re.MULTILINE)

_TRACKED = {
    "status", "project", "components", "type", "priority", "reporter", "assignee",
    "resolution", "labels", "affects versions", "fix versions", "sprint",
}


def handles(suffix: str) -> bool:
    return suffix.lower() in {".md", ".txt", ".json"}


def parse(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".json":
        return _parse_json(path, raw, source_type=source_type, source_name=source_name, doc_id=doc_id)

    text = prepare(raw)
    match = _HEADER.search(text)
    if not match:
        # Not a Jira export after all - treat it as prose rather than losing it.
        return parse_prose(path, source_type=source_type, source_name=source_name, doc_id=doc_id, settings=settings)

    key = match.group("key")
    summary = match.group("summary").strip()
    # Fields are tab-separated in a Jira export, so they must be read from the raw
    # text: whitespace normalisation collapses those tabs and merges "Type: Bug
    # Priority: Medium" into a single value.
    fields = _fields(raw.replace("\r\n", "\n"))
    description, comments = _split_body(text[match.end() :])

    common = base_metadata(
        source_type=source_type,
        source_name=source_name,
        doc_id=doc_id,
        doc_title=f"{key} {summary}",
        text=text,
        ticket_key=key,
        ticket_summary=summary,
        status=fields.get("status", ""),
        issue_type=fields.get("type", ""),
        priority=fields.get("priority", ""),
        reporter=fields.get("reporter", ""),
        assignee=fields.get("assignee", ""),
        labels=fields.get("labels", ""),
        components=fields.get("components", ""),
        created_at=match.group("created").strip(),
    )

    chunks: list[Chunk] = []
    header_lines = [f"JIRA {key} - {summary}"]
    for name in ("status", "type", "priority", "project", "components", "reporter", "assignee", "labels"):
        if fields.get(name):
            header_lines.append(f"{name.title()}: {fields[name]}")
    header_lines.append(f"Created: {match.group('created').strip()} | Updated: {match.group('updated').strip()}")
    body = "\n".join(header_lines) + (f"\n\nDescription:\n{description}" if description else "")

    chunks.append(Chunk(text=body, metadata={**common, "chunk_index": 0, "part": "ticket"}))

    if comments.strip():
        chunks.append(
            Chunk(
                text=f"JIRA {key} - comment thread\n\n{comments.strip()}",
                metadata={**common, "chunk_index": 1, "part": "comments", "comment_count": len(_COMMENT.findall(comments))},
            )
        )
    return chunks


def _fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in body.split("\n")[:40]:
        if not line.strip() or "\t" not in line and ":" not in line:
            continue
        for name, value in _FIELD_PAIR.findall(line):
            key = name.strip().lower()
            if key in _TRACKED and value.strip():
                fields[key] = value.strip()
    return fields


def _split_body(body: str) -> tuple[str, str]:
    """Return (description, comments) halves of the ticket body."""
    stop = _STOP.search(body)
    head = body[: stop.start()] if stop else body
    tail = body[stop.start() :] if stop else ""

    description_match = _DESCRIPTION.search(head)
    description = head[description_match.end() :] if description_match else head
    description = "\n".join(
        line for line in description.split("\n") if not _LINE_IS_FIELD(line)
    ).strip()

    comments = tail
    if tail.lstrip().lower().startswith("comments"):
        comments = tail.lstrip()[len("comments") :]
    comments = re.sub(r"Generated at .*$", "", comments, flags=re.DOTALL).strip()
    return description, comments


def _LINE_IS_FIELD(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    name = stripped.split(":", 1)[0].strip().lower() if ":" in stripped else ""
    return name in _TRACKED


def _parse_json(
    path: Path, raw: str, *, source_type: str, source_name: str, doc_id: str
) -> list[Chunk]:
    """Minimal support for raw Jira REST payloads (``fields`` wrapper)."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return []
    issues = payload if isinstance(payload, list) else payload.get("issues", [payload])
    chunks: list[Chunk] = []
    for issue in issues:
        fields = issue.get("fields", issue)
        key = issue.get("key") or fields.get("key", "")
        summary = fields.get("summary", "")
        parts = [f"JIRA {key} - {summary}"] if key else [summary]
        for label, value in (
            ("Status", (fields.get("status") or {}).get("name")),
            ("Type", (fields.get("issuetype") or {}).get("name")),
            ("Priority", (fields.get("priority") or {}).get("name")),
            ("Assignee", (fields.get("assignee") or {}).get("displayName")),
            ("Labels", ", ".join(fields.get("labels") or [])),
        ):
            if value:
                parts.append(f"{label}: {value}")
        if fields.get("description"):
            parts.append(str(fields["description"]))
        chunks.append(
            Chunk(
                text="\n".join(parts),
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=f"{doc_id}#{key}",
                    doc_title=f"{key} {summary}".strip() or path.name,
                    ticket_key=key,
                    status=(fields.get("status") or {}).get("name", ""),
                    priority=(fields.get("priority") or {}).get("name", ""),
                    labels=", ".join(fields.get("labels") or []),
                    chunk_index=len(chunks),
                ),
            )
        )
    return chunks
