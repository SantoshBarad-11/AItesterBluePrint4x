"""Parser dispatch: source folder -> parser module -> ``list[Chunk]``."""

from __future__ import annotations

from pathlib import Path

from ..config import Settings
from ..schema import Chunk
from . import code, diagram, logs, prose, tabular, tickets, transcript

MODULES = {
    "prose": prose,
    "code": code,
    "tickets": tickets,
    "transcript": transcript,
    "diagram": diagram,
    "logs": logs,
    "testcases": tabular,
}

SKIP_PARSER = "skip"


def parse_file(
    *,
    parser: str,
    path: Path,
    source_type: str,
    source_name: str,
    doc_id: str,
    settings: Settings,
    repo: str = "",
) -> list[Chunk]:
    module = MODULES.get(parser)
    if module is None:
        return []
    kwargs = {
        "source_type": source_type,
        "source_name": source_name,
        "doc_id": doc_id,
        "settings": settings,
    }
    if parser == "code":
        kwargs["repo"] = repo
    try:
        return module.parse(path, **kwargs)
    except Exception as error:  # a single bad file must not abort an ingest
        print(f"  ! {path.name}: {type(error).__name__}: {error}")
        return []
