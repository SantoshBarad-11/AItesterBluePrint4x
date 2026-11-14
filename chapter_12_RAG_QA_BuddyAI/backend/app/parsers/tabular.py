"""Test-case spreadsheet parsing (CSV / XLSX).

A test case is already atomic, so the rule here is the opposite of prose: **one
row becomes exactly one chunk, with zero overlap**. Overlapping windows over
tabular data duplicate rows across chunks, which produces citations that point
at the wrong test case - the single worst failure mode for a QA knowledge base.

The row is rendered into a sentence a human (and an embedding model) can read,
instead of being dumped as a comma-separated blob.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

from ..config import Settings
from ..schema import Chunk
from .common import base_metadata, prepare

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "test_case_id": (
        "test case id", "testcase id", "test case no", "tc id", "tc no", "case id",
        "test id", "id", "key", "test case #",
    ),
    "title": (
        "title", "summary", "test case", "test case name", "test case title",
        "name", "scenario", "test scenario", "description",
    ),
    "module": ("module", "component", "feature", "area", "suite", "epic"),
    "priority": ("priority", "severity", "prio"),
    "type": ("type", "test type", "case type", "category", "test category"),
    "preconditions": ("precondition", "preconditions", "pre-condition", "pre conditions", "prerequisite"),
    "steps": ("steps", "test steps", "step", "steps to reproduce", "action", "actions", "test procedure"),
    "expected": ("expected", "expected result", "expected results", "expected behaviour", "expected behavior", "expectation"),
    "actual": ("actual", "actual result", "actual results"),
    "status": ("status", "execution status", "result", "test result"),
    "owner": ("owner", "assignee", "author", "tester", "created by", "designed by"),
    "automation": ("automation", "automated", "automation status", "automated?", "is automated"),
    "jira": ("jira", "jira id", "jira key", "defect id", "bug id", "linked issue", "linked jira", "issue key"),
    "tags": ("tags", "labels", "tag"),
}

_ALIAS_LOOKUP = {
    alias: field for field, aliases in FIELD_ALIASES.items() for alias in aliases
}
# Order matters when rendering: the answer-worthy fields come first.
_RENDER_ORDER = (
    "module", "priority", "type", "status", "owner", "automation", "jira", "tags",
    "preconditions", "steps", "expected", "actual",
)


def handles(suffix: str) -> bool:
    return suffix.lower() in {".csv", ".xlsx", ".xlsm"}


def parse(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    suffix = path.suffix.lower()
    rows: list[dict[str, Any]]
    if suffix in {".xlsx", ".xlsm"}:
        rows = list(_xlsx_rows(path))
    else:
        rows = list(_csv_rows(path))

    rows = [row for row in rows if any(str(value).strip() for value in row.values())]
    if not rows:
        return []

    chunks: list[Chunk] = []
    for position, row in enumerate(rows, start=1):
        test_id = str(row.get("test_case_id") or "").strip() or f"row-{position}"
        title = str(row.get("title") or "").strip() or f"Test case {test_id}"
        chunks.append(
            Chunk(
                text=_render(test_id, title, row),
                metadata=base_metadata(
                    source_type=source_type,
                    source_name=source_name,
                    doc_id=doc_id,
                    doc_title=path.name,
                    test_case_id=test_id,
                    test_case_title=title,
                    module=str(row.get("module") or "").strip(),
                    priority=str(row.get("priority") or "").strip(),
                    case_type=str(row.get("type") or "").strip(),
                    test_status=str(row.get("status") or "").strip(),
                    owner=str(row.get("owner") or "").strip(),
                    jira_key=str(row.get("jira") or "").strip(),
                    chunk_index=position - 1,
                    part="test_case",
                ),
            )
        )

    chunks.extend(_module_rollups(chunks, path))
    return chunks


def _render(test_id: str, title: str, row: dict[str, Any]) -> str:
    lines = [f"Test Case {test_id} - {title}"]
    summary = [
        f"{field.replace('_', ' ').title()}: {row[field]}"
        for field in _RENDER_ORDER[:7]
        if str(row.get(field) or "").strip()
    ]
    if summary:
        lines.append(" | ".join(summary))
    for field in ("preconditions", "steps", "expected", "actual"):
        value = str(row.get(field) or "").strip()
        if value:
            lines.append(f"{field.title()}: {value}")
    for key, value in row.items():
        if key in _RENDER_ORDER or key in {"test_case_id", "title"}:
            continue
        text = str(value or "").strip()
        if text:
            lines.append(f"{key.replace('_', ' ').title()}: {text}")
    return prepare("\n".join(lines))


def _module_rollups(chunks: list[Chunk], path: Path) -> list[Chunk]:
    """One extra chunk per module so "what is covered in checkout?" is answerable."""
    grouped: dict[str, list[str]] = {}
    for chunk in chunks:
        module = str(chunk.metadata.get("module") or "").strip()
        if not module:
            continue
        grouped.setdefault(module, []).append(
            f"{chunk.metadata.get('test_case_id')} {chunk.metadata.get('test_case_title')}"
        )

    rollups: list[Chunk] = []
    for module, entries in grouped.items():
        if len(entries) < 2:
            continue
        text = f"Module {module} - {len(entries)} test cases\n" + "\n".join(f"- {entry}" for entry in entries)
        rollups.append(
            Chunk(
                text=text,
                metadata=base_metadata(
                    source_type="test_case_rollup",
                    source_name=chunks[0].metadata.get("source_name", ""),
                    doc_id=chunks[0].metadata.get("doc_id", path.name),
                    doc_title=f"{path.name} - module {module}",
                    module=module,
                    test_case_count=len(entries),
                    chunk_index=len(chunks) + len(rollups),
                    part="module_rollup",
                ),
            )
        )
    return rollups


def _csv_rows(path: Path) -> Iterable[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(text.splitlines(), dialect)
    yield from _dictify(reader)


def _xlsx_rows(path: Path) -> Iterable[dict[str, Any]]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            rows = ([cell for cell in row] for row in sheet.iter_rows(values_only=True))
            yield from _dictify(rows)
    finally:
        workbook.close()


def _dictify(rows: Iterable[Iterable[Any]]) -> Iterable[dict[str, Any]]:
    headers: list[str] = []
    for raw in rows:
        values = ["" if value is None else str(value).strip() for value in raw]
        if not headers:
            if sum(1 for value in values if value) < 2:
                continue
            headers = [_canonical(header, index) for index, header in enumerate(values)]
            continue
        if not any(values):
            continue
        yield {header: value for header, value in zip(headers, values) if header}


def _canonical(header: str, index: int) -> str:
    key = header.strip().lower().lstrip("\ufeff")
    if key in _ALIAS_LOOKUP:
        return _ALIAS_LOOKUP[key]
    if not key:
        return f"column_{index + 1}"
    return key.replace(" ", "_").replace("-", "_")
