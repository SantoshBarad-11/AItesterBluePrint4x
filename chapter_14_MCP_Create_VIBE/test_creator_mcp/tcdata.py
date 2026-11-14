"""Load, validate and index the VWO test-case CSV.

The CSV is the source of truth. Everything is validated once at load so that tools
can assume a clean dataset: no empty cells, unique keys, and a known priority scale.

Priority is a *ranked* domain (Highest > High > Medium > Low). Sorting it as text gives
High < Highest < Low < Medium, which is wrong, so the rank map below is the single place
ordering is defined.
"""

from __future__ import annotations

import csv
import hashlib
import os
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any

COLUMNS = (
    "Issue Type",
    "Issue Key",
    "Summary",
    "Description",
    "Priority",
    "Component",
    "Labels",
    "Test Type",
    "Preconditions",
    "Steps",
    "Expected Result",
    "Browser",
    "Device",
    "Status",
)

# Highest first. Alphabetical order would be wrong for three of these four.
PRIORITY_RANK = {"Highest": 0, "High": 1, "Medium": 2, "Low": 3}
DEFAULT_STATUSES = ("Ready", "Automated")
STEP_SEPARATOR = " | "
SUMMARY_PATTERN = re.compile(r"^\[(?P<component>[^\]]+)\]\s+(?P<test_type>[^:]+):\s+(?P<action>.+)$")

# Correctness depends on these two domains, so an unknown value is a hard error.
# The other dimensions are additive: a new browser or component is not a reason to
# refuse to start, so those are reported instead of fatal.
CRITICAL_DOMAINS = ("Priority", "Status")

_ENV_VAR = "TC_CSV_PATH"
_DEFAULT_RELATIVE = pathlib.Path("..") / "data" / "vwo_5000_test_cases.csv"


class DataError(RuntimeError):
    """Raised when the CSV does not match the contract the tools rely on."""


def resolve_csv_path() -> pathlib.Path:
    """Locate the CSV: explicit env var first, otherwise the chapter's data folder."""
    override = os.environ.get(_ENV_VAR)
    if override:
        candidate = pathlib.Path(override).expanduser()
        if not candidate.is_file():
            raise DataError(f"{_ENV_VAR} points at {candidate}, which is not a file")
        return candidate.resolve()

    candidate = (pathlib.Path(__file__).parent / _DEFAULT_RELATIVE).resolve()
    if not candidate.is_file():
        raise DataError(
            f"test-case CSV not found at {candidate}. Set {_ENV_VAR} to its full path."
        )
    return candidate


def parse_steps(raw: str) -> list[str]:
    """Split the pipe-separated numbered steps into a list."""
    return [part.strip() for part in raw.split(STEP_SEPARATOR) if part.strip()]


def scenario_key(record: dict[str, Any]) -> str:
    """Identity of a scenario, ignoring browser/device/priority/status.

    Five thousand rows collapse to 4,534 scenarios, so tools that rank cases need a way
    to collapse permutations of the same scenario.
    """
    joined = "\x1f".join(
        (record.get(field) or "") for field in ("Summary", "Steps", "Expected Result")
    )
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]


@dataclass
class Dataset:
    records: tuple[dict[str, Any], ...]
    by_key: dict[str, dict[str, Any]]
    by_component: dict[str, tuple[dict[str, Any], ...]]
    scenarios: dict[str, tuple[dict[str, Any], ...]]
    enums: dict[str, list[str]]
    enum_counts: dict[str, dict[str, int]]
    source: pathlib.Path
    sha256: str
    size_bytes: int
    mtime: float
    warnings: list[str] = field(default_factory=list)

    @property
    def rows(self) -> int:
        return len(self.records)

    @property
    def data_version(self) -> str:
        return f"{self.rows} rows @ {self.sha256[:12]}"

    def version_block(self) -> dict[str, Any]:
        """Identity of the loaded revision.

        Only the file *name* is exposed by default: this payload is returned to whoever is
        connected, which for a shared or tunnelled server is not necessarily the machine that
        owns the file. Set TC_SHOW_SOURCE_PATH=1 to include the full path when debugging.
        """
        block: dict[str, Any] = {
            "rows": self.rows,
            "sha256": self.sha256,
            "data_version": self.data_version,
            "source": self.source.name,
            "size_bytes": self.size_bytes,
        }
        if os.environ.get("TC_SHOW_SOURCE_PATH") == "1":
            block["source_path"] = str(self.source)
        return block


def _load_rows(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [column for column in COLUMNS if column not in header]
        if missing:
            raise DataError(f"missing columns: {missing}; header was {header}")
        return [{column: (row.get(column) or "").strip() for column in COLUMNS} for row in reader]


def _validate(rows: list[dict[str, str]], path: pathlib.Path) -> list[str]:
    if not rows:
        raise DataError(f"{path} has a header but no data rows")

    empty = [
        f"row {index + 2} field {column!r}"
        for index, row in enumerate(rows)
        for column in COLUMNS
        if not row[column]
    ]
    if empty:
        raise DataError(
            f"{len(empty)} empty cell(s); first few: {empty[:5]}. "
            "Tools assume every cell is populated."
        )

    seen: set[str] = set()
    duplicates: list[str] = []
    for row in rows:
        key = row["Issue Key"]
        if key in seen:
            duplicates.append(key)
        seen.add(key)
    if duplicates:
        raise DataError(f"duplicate Issue Key(s): {duplicates[:5]}")

    warnings: list[str] = []
    for domain in CRITICAL_DOMAINS:
        seen_values = {row[domain] for row in rows}
        if domain == "Priority":
            unknown = sorted(seen_values - set(PRIORITY_RANK))
        else:
            unknown = sorted(seen_values - set(DEFAULT_STATUSES) - {"Draft", "Deprecated"})
        if unknown:
            known = sorted(PRIORITY_RANK) if domain == "Priority" else ["Ready", "Automated", "Draft", "Deprecated"]
            raise DataError(
                f"unknown {domain} value(s) {unknown}. Known: {known}. "
                "Ordering and default filtering depend on this domain, so this is fatal."
            )

    for domain in ("Component", "Test Type", "Browser", "Device"):
        warnings.append(f"{domain} has {len({row[domain] for row in rows})} distinct values")

    deviations = sum(1 for row in rows if not SUMMARY_PATTERN.match(row["Summary"]))
    if deviations:
        warnings.append(
            f"{deviations} row(s) whose Summary is not '[Component] Test Type: action'"
        )
    return warnings


def load(path: pathlib.Path | None = None) -> Dataset:
    """Read, validate and index the CSV. Raises DataError on contract violations."""
    csv_path = path or resolve_csv_path()
    raw = csv_path.read_bytes()
    rows = _load_rows(csv_path)
    warnings = _validate(rows, csv_path)

    records: list[dict[str, Any]] = []
    for row in rows:
        match = SUMMARY_PATTERN.match(row["Summary"])
        record: dict[str, Any] = dict(row)
        record["priority_rank"] = PRIORITY_RANK[row["Priority"]]
        record["key_number"] = int(re.sub(r"\D", "", row["Issue Key"]) or 0)
        record["steps_list"] = parse_steps(row["Steps"])
        record["summary_component"] = match.group("component") if match else None
        record["summary_test_type"] = match.group("test_type").strip() if match else None
        record["scenario_key"] = scenario_key(record)
        records.append(record)

    records.sort(key=lambda item: (item["priority_rank"], item["key_number"]))

    by_key = {record["Issue Key"]: record for record in records}
    by_component: dict[str, list[dict[str, Any]]] = {}
    scenarios: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        by_component.setdefault(record["Component"], []).append(record)
        scenarios.setdefault(record["scenario_key"], []).append(record)

    domains = ("Priority", "Status", "Test Type", "Component", "Browser", "Device", "Issue Type")
    enum_counts = {
        domain: {
            value: sum(1 for record in records if record[domain] == value)
            for value in sorted({record[domain] for record in records})
        }
        for domain in domains
    }
    enums = {
        "Priority": sorted(enum_counts["Priority"], key=lambda value: PRIORITY_RANK[value]),
        "Status": sorted(enum_counts["Status"]),
        "Test Type": sorted(enum_counts["Test Type"]),
        "Component": sorted(enum_counts["Component"]),
        "Browser": sorted(enum_counts["Browser"]),
        "Device": sorted(enum_counts["Device"]),
    }

    return Dataset(
        records=tuple(records),
        by_key=by_key,
        by_component={name: tuple(items) for name, items in by_component.items()},
        scenarios={key: tuple(items) for key, items in scenarios.items()},
        enums=enums,
        enum_counts=enum_counts,
        source=csv_path,
        sha256=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw),
        mtime=csv_path.stat().st_mtime,
        warnings=warnings,
    )
