"""The source registry: one entry per data source in ``Data/``.

This is the single place that knows where documents live, which parser owns them
and which chunk profile applies. Adding source #11 later means adding one row
here, not touching the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import DATA_DIR


@dataclass(frozen=True)
class SourceSpec:
    key: str
    source_type: str
    folder: str
    parser: str
    label: str
    phase: int = 1
    optional: bool = False

    @property
    def path(self) -> Path:
        return DATA_DIR / self.folder

    @property
    def exists(self) -> bool:
        return self.path.is_dir()


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec("jira", "jira_ticket", "01_JIRA_Tickets", "tickets", "JIRA tickets"),
    SourceSpec("company_docs", "company_doc", "02_Company_Docs", "prose", "Company docs (PDF / MD)"),
    SourceSpec("meetings", "meeting_note", "03_Meeting_Notes", "transcript", "Meeting notes & transcripts"),
    SourceSpec("lucid", "diagram", "04_Lucid_charts", "diagram", "Lucid chart exports"),
    SourceSpec("prd", "prd", "05_PRD_SRS_BRD_FRDs", "prose", "PRD / SRS / BRD / FRD"),
    SourceSpec("jenkins", "jenkins_log", "06_Jenkins_Logs", "logs", "Jenkins logs & results"),
    SourceSpec("code", "code", "07_Source_Codes", "code", "Selenium & Playwright repos"),
    SourceSpec(
        "testcases",
        "test_case",
        "08_Test_Cases",
        "testcases",
        "Test case spreadsheets",
        optional=True,
    ),
    SourceSpec(
        "figma",
        "figma",
        "06_Figma_Desings",
        "skip",
        "Figma designs (phase 2)",
        phase=2,
        optional=True,
    ),
)

BY_KEY = {spec.key: spec for spec in SOURCES}
BY_TYPE = {spec.source_type: spec for spec in SOURCES}


def active_sources(include_optional: bool = True) -> list[SourceSpec]:
    """Phase 1 sources that exist on disk right now."""
    return [
        spec
        for spec in SOURCES
        if spec.phase == 1
        and spec.parser != "skip"
        and spec.exists
        and (include_optional or not spec.optional)
    ]


def source_summary() -> list[dict[str, object]]:
    """Registry view used by ``/api/sources`` and the ingestion report."""
    summary: list[dict[str, object]] = []
    for spec in SOURCES:
        summary.append(
            {
                "key": spec.key,
                "sourceType": spec.source_type,
                "folder": spec.folder,
                "label": spec.label,
                "parser": spec.parser,
                "phase": spec.phase,
                "optional": spec.optional,
                "exists": spec.exists,
                "path": str(spec.path),
            }
        )
    return summary
