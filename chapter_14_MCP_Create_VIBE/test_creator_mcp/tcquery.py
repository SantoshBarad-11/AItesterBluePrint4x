"""The single place where filtering, ordering, limiting and projection are defined.

Every tool funnels through :func:`collect`, so behaviour cannot drift between tools.

Conventions enforced here:
  * unknown filter values raise, listing the valid ones (a silent empty result is the
    most expensive failure mode for a caller)
  * Deprecated rows are excluded unless asked for
  * ordering is always deterministic (priority rank, then Issue Key)
  * limits are clamped to a cap so a caller cannot pull the whole suite into context
"""

from __future__ import annotations

from typing import Any

from tcdata import PRIORITY_RANK, Dataset

DEFAULT_LIMIT = 10
MAX_LIMIT = 50
DETAIL_LEVELS = ("brief", "standard", "full")
SORT_KEYS = ("priority", "issue_key", "component", "status", "test_type")
TEXT_FIELDS = ("Summary", "Description", "Steps", "Expected Result")

BRIEF_FIELDS = ("Issue Key", "Summary", "Priority", "Component", "Test Type", "Status")
STANDARD_EXTRA = ("Issue Type", "Browser", "Device", "Labels")
FULL_EXTRA = ("Description", "Preconditions", "Expected Result")


def canonical_values(dataset: Dataset, domain: str, values: list[str] | None) -> list[str]:
    """Resolve values against a domain case-insensitively, or fail loudly."""
    if not values:
        return []
    valid = dataset.enums.get(domain, [])
    lookup = {value.casefold(): value for value in valid}
    resolved: list[str] = []
    unknown: list[str] = []
    for value in values:
        key = str(value).strip().casefold()
        found = lookup.get(key)
        if found is None:
            unknown.append(value)
        elif found not in resolved:
            resolved.append(found)
    if unknown:
        raise ValueError(f"unknown {domain} value(s): {unknown}. Valid values: {valid}")
    return resolved


def _rank_of(dataset: Dataset, priority: str) -> int:
    resolved = canonical_values(dataset, "Priority", [priority])
    if not resolved:
        raise ValueError("priority must be one of: " + ", ".join(dataset.enums["Priority"]))
    return PRIORITY_RANK[resolved[0]]


def _matches_text(record: dict[str, Any], terms: list[str]) -> bool:
    haystack = "\x1f".join(record[field] for field in TEXT_FIELDS).casefold()
    return all(term in haystack for term in terms)


def _sort_key(record: dict[str, Any], sort: str) -> tuple:
    rank, number = record["priority_rank"], record["key_number"]
    if sort == "issue_key":
        return (number,)
    if sort == "component":
        return (record["Component"].casefold(), rank, number)
    if sort == "status":
        return (record["Status"].casefold(), rank, number)
    if sort == "test_type":
        return (record["Test Type"].casefold(), rank, number)
    return (rank, number)


def _check_common(sort: str, detail: str, limit: int, offset: int) -> None:
    if sort not in SORT_KEYS:
        raise ValueError(f"sort must be one of {list(SORT_KEYS)}, got {sort!r}")
    if detail not in DETAIL_LEVELS:
        raise ValueError(f"detail must be one of {list(DETAIL_LEVELS)}, got {detail!r}")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")
    if offset < 0:
        raise ValueError("offset must be zero or greater")


def collect(
    dataset: Dataset,
    *,
    components: list[str] | None = None,
    priorities: list[str] | None = None,
    min_priority: str | None = None,
    statuses: list[str] | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    issue_keys: list[str] | None = None,
    text: str | None = None,
    sort: str = "priority",
    exclude_deprecated: bool = True,
    dedupe_scenarios: bool = False,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Apply every filter, order the result deterministically. Returns (rows, notes, applied)."""
    notes: list[str] = []

    wanted_components = canonical_values(dataset, "Component", components)
    wanted_priorities = canonical_values(dataset, "Priority", priorities)
    wanted_types = canonical_values(dataset, "Test Type", test_types)
    wanted_browsers = canonical_values(dataset, "Browser", browsers)
    wanted_devices = canonical_values(dataset, "Device", devices)
    wanted_statuses = canonical_values(dataset, "Status", statuses)
    wanted_keys = {key.strip().upper() for key in (issue_keys or []) if key.strip()}
    min_rank = _rank_of(dataset, min_priority) if min_priority else None

    if wanted_keys:
        unknown_keys = sorted(key for key in wanted_keys if key not in dataset.by_key)
        if unknown_keys:
            raise ValueError(f"unknown Issue Key(s): {unknown_keys[:10]}")
        records: list[dict[str, Any]] = [dataset.by_key[key] for key in wanted_keys]
    else:
        records = list(dataset.records)

    if not wanted_statuses:
        if exclude_deprecated:
            wanted_statuses = ["Ready", "Automated", "Draft"]
            notes.append("statuses defaulted to Ready, Automated, Draft (Deprecated excluded)")
        else:
            wanted_statuses = list(dataset.enums["Status"])

    terms = [term.casefold() for term in (text or "").split() if term.strip()]

    matched: list[dict[str, Any]] = []
    for record in records:
        if wanted_components and record["Component"] not in wanted_components:
            continue
        if wanted_priorities and record["Priority"] not in wanted_priorities:
            continue
        if min_rank is not None and record["priority_rank"] > min_rank:
            continue
        if wanted_statuses and record["Status"] not in wanted_statuses:
            continue
        if wanted_types and record["Test Type"] not in wanted_types:
            continue
        if wanted_browsers and record["Browser"] not in wanted_browsers:
            continue
        if wanted_devices and record["Device"] not in wanted_devices:
            continue
        if terms and not _matches_text(record, terms):
            continue
        matched.append(record)

    matched.sort(key=lambda record: _sort_key(record, sort))

    if dedupe_scenarios:
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for record in matched:
            if record["scenario_key"] in seen:
                continue
            seen.add(record["scenario_key"])
            unique.append(record)
        if len(unique) != len(matched):
            notes.append(
                f"collapsed {len(matched) - len(unique)} row(s) that repeat the same "
                "scenario on another browser/device/priority"
            )
        matched = unique

    applied = {
        "components": wanted_components or None,
        "priorities": wanted_priorities or None,
        "min_priority": min_priority or None,
        "statuses": wanted_statuses,
        "test_types": wanted_types or None,
        "browsers": wanted_browsers or None,
        "devices": wanted_devices or None,
        "issue_keys": sorted(wanted_keys) or None,
        "text": text or None,
        "sort": sort,
        "dedupe_scenarios": dedupe_scenarios,
    }
    return matched, notes, applied


def project(record: dict[str, Any], detail: str) -> dict[str, Any]:
    """Shape one record according to the requested detail level."""
    if detail not in DETAIL_LEVELS:
        raise ValueError(f"detail must be one of {list(DETAIL_LEVELS)}, got {detail!r}")

    result = {field: record[field] for field in BRIEF_FIELDS}
    if detail in ("standard", "full"):
        result.update({field: record[field] for field in STANDARD_EXTRA})
    if detail == "full":
        result.update({field: record[field] for field in FULL_EXTRA})
        result["Steps"] = record["steps_list"]
        result["step_count"] = len(record["steps_list"])
    return result


def _envelope(
    dataset: Dataset,
    rows: list[dict[str, Any]],
    notes: list[str],
    applied: dict[str, Any],
    *,
    offset: int,
    limit: int,
    detail: str,
) -> dict[str, Any]:
    page = rows[offset : offset + limit]
    response: dict[str, Any] = {
        **dataset.version_block(),
        "matched": len(rows),
        "returned": len(page),
        "offset": offset,
        "limit": limit,
        "truncated": offset + len(page) < len(rows),
        "filters": {**applied, "detail": detail},
        "results": [project(record, detail) for record in page],
    }
    remaining = len(rows) - offset - len(page)
    if remaining > 0:
        notes.append(
            f"{remaining} more row(s) match; raise offset (next offset: {offset + len(page)}) "
            "or narrow the filters"
        )
    if notes:
        response["notes"] = notes
    return response


def search(
    dataset: Dataset,
    *,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
    detail: str = "brief",
    sort: str = "priority",
    **filters: Any,
) -> dict[str, Any]:
    """Filter, order, page and project test cases. Returns a response envelope."""
    _check_common(sort, detail, limit, offset)
    effective_limit = min(limit, MAX_LIMIT)
    rows, notes, applied = collect(dataset, sort=sort, **filters)
    if limit > MAX_LIMIT:
        notes.insert(0, f"limit clamped from {limit} to {MAX_LIMIT}")
    return _envelope(dataset, rows, notes, applied, offset=offset, limit=effective_limit, detail=detail)


def search_after(
    dataset: Dataset,
    after_issue_key: str,
    *,
    limit: int = DEFAULT_LIMIT,
    detail: str = "brief",
    sort: str = "priority",
    **filters: Any,
) -> dict[str, Any]:
    """Resume paging from a cursor key, so callers need not track offsets."""
    _check_common(sort, detail, limit, 0)
    key = after_issue_key.strip().upper()
    if key not in dataset.by_key:
        raise ValueError(f"unknown Issue Key: {key!r}")

    rows, notes, applied = collect(dataset, sort=sort, **filters)
    position = next(
        (index for index, record in enumerate(rows) if record["Issue Key"] == key), None
    )
    if position is None:
        raise ValueError(
            f"{key} does not match the current filters, so it cannot act as a cursor. "
            "Drop filters or start from get_top_test_cases."
        )
    return _envelope(
        dataset,
        rows,
        notes,
        applied,
        offset=position + 1,
        limit=min(limit, MAX_LIMIT),
        detail=detail,
    )


def coverage_overview(dataset: Dataset) -> dict[str, Any]:
    """Per-component readiness: totals and counts by status and priority."""
    statuses = dataset.enums["Status"]
    priorities = dataset.enums["Priority"]
    modules: list[dict[str, Any]] = []
    for component in dataset.enums["Component"]:
        rows = dataset.by_component[component]
        modules.append(
            {
                "component": component,
                "total": len(rows),
                "by_status": {
                    status: sum(1 for row in rows if row["Status"] == status) for status in statuses
                },
                "by_priority": {
                    priority: sum(1 for row in rows if row["Priority"] == priority)
                    for priority in priorities
                },
                "executable": sum(1 for row in rows if row["Status"] in ("Ready", "Automated")),
                "automated": sum(1 for row in rows if row["Status"] == "Automated"),
            }
        )
    return {
        **dataset.version_block(),
        "component_count": len(modules),
        "statuses": statuses,
        "priorities": priorities,
        "components": modules,
    }
