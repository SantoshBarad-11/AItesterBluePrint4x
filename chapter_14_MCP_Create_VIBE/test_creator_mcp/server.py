"""TestCreator MCP — read-only tools over the VWO 5,000-case regression suite.

Run it (stdio, for an MCP client):

    python server.py

Run it (HTTP, for sharing with the team):

    python server.py --transport http --host 0.0.0.0 --port 8765

Data comes from ../data/vwo_5000_test_cases.csv, or from TC_CSV_PATH. The file is
re-read when it changes, so QA can refresh the suite without restarting the server.

This server never writes to the dataset. There is no mutating tool.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Any

from fastmcp import FastMCP

import tcanalysis
import tcdata
import tcquery

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
LOGGER = logging.getLogger("testcreator-mcp")

INSTRUCTIONS = """
Read-only access to the VWO regression suite (5,000 cases, 17 modules).

How to use these tools well:
- Call describe_dataset or list_enum_values first if you are unsure what exists.
- Use search_test_cases for anything filterable; it is the general-purpose tool.
- Use get_top_test_cases to answer "what should I run for module X?" — it ranks by
  priority (Highest > High > Medium > Low) and collapses repeats of the same scenario
  across browsers/devices, so the count reflects distinct scenarios, not rows.
- Results are capped (default 10, maximum 50). For bulk work, page with offset or use
  get_next_test_cases, rather than asking for more rows.
- Every response carries data_version. Quote it when reporting so an answer can be tied
  to a specific revision of the suite.
- Statuses Ready/Automated/Draft are used by default; Deprecated rows are excluded
  unless you pass statuses explicitly.
""".strip()

mcp = FastMCP(name="TestCreator MCP", instructions=INSTRUCTIONS)

_dataset: tcdata.Dataset | None = None
_dataset_stamp: tuple[float, int] | None = None


def get_dataset(*, force: bool = False) -> tcdata.Dataset:
    """Return the indexed dataset, reloading it when the CSV changes on disk."""
    global _dataset, _dataset_stamp

    path = tcdata.resolve_csv_path()
    stat = path.stat()
    stamp = (stat.st_mtime, stat.st_size)

    if force or _dataset is None or _dataset_stamp != stamp:
        _dataset = tcdata.load(path)
        _dataset_stamp = stamp
        LOGGER.info(
            "loaded %s rows from %s (data_version=%s)",
            _dataset.rows,
            path,
            _dataset.data_version,
        )
    return _dataset


FIELD_REFERENCE: tuple[dict[str, Any], ...] = (
    {
        "column": "Issue Key",
        "type": "string",
        "format": "VWO-<number>, unique, contiguous",
        "notes": "The only stable identity. Use it in every handoff and follow-up call.",
    },
    {
        "column": "Summary",
        "type": "string",
        "format": "[Component] Test Type: action",
        "example": "[Reports] Functional: verify date range filter",
        "notes": "The bracketed component always equals the Component column; do not filter on both.",
    },
    {
        "column": "Description",
        "type": "string",
        "format": "As a QA engineer, <action> ... on <device> (<browser>).",
    },
    {"column": "Priority", "type": "enum", "allowed": ["Highest", "High", "Medium", "Low"],
     "notes": "Ranked domain, not alphabetical. Highest outranks High."},
    {"column": "Component", "type": "enum", "notes": "17 modules, ~270-333 rows each."},
    {"column": "Labels", "type": "string", "format": "<component-slug> <type-slug> regression",
     "notes": "Derivable from Component and Test Type; 'regression' appears twice on Regression-type rows."},
    {"column": "Test Type", "type": "enum",
     "allowed": ["Functional", "Negative", "UI/UX", "API", "Boundary", "Regression", "Security",
                 "Accessibility", "Performance"]},
    {"column": "Preconditions", "type": "string", "format": "semicolon-separated prerequisites"},
    {"column": "Steps", "type": "string",
     "format": "1. ... | 2. ... | 3. ... | 4. ...", "notes": "Pipe separated; returned as a list at detail='full'."},
    {"column": "Expected Result", "type": "string"},
    {"column": "Browser", "type": "enum", "allowed": ["Chrome 148", "Edge 148", "Firefox 141", "Safari 19"]},
    {"column": "Device", "type": "enum", "allowed": ["desktop", "mobile (Android)", "mobile (iOS)", "tablet"]},
    {"column": "Status", "type": "enum", "allowed": ["Ready", "Automated", "Draft", "Deprecated"],
     "notes": "Deprecated is excluded from results by default."},
)


@mcp.tool
def describe_dataset() -> dict[str, Any]:
    """Describe the loaded test-case dataset.

    Returns the row count, columns, the data_version fingerprint, the source file and
    any validation warnings. Use this first to confirm which revision you are querying.
    """
    dataset = get_dataset()
    scenarios = {record["scenario_key"] for record in dataset.records}
    return {
        **dataset.version_block(),
        "columns": list(tcdata.COLUMNS),
        "components": len(dataset.enums["Component"]),
        "priorities_in_rank_order": dataset.enums["Priority"],
        "statuses": dataset.enums["Status"],
        "test_types": dataset.enums["Test Type"],
        "distinct_scenarios": len(scenarios),
        "repeated_scenarios": sum(
            1 for group in dataset.scenarios.values() if len(group) > 1
        ),
        "empty_cells": 0,
        "read_only": True,
        "warnings": dataset.warnings,
    }


@mcp.tool
def get_field_reference() -> dict[str, Any]:
    """Return the contract for every column: type, allowed values and format rules.

    Useful before authoring or validating a test case, and before building filters.
    """
    dataset = get_dataset()
    return {
        **dataset.version_block(),
        "columns": list(FIELD_REFERENCE),
        "priority_rank_order": [value for value in dataset.enums["Priority"]],
    }


@mcp.tool
def list_components() -> dict[str, Any]:
    """List all modules with their case counts and executability.

    Each entry gives the total, how many are runnable (Ready or Automated), how many are
    automated, and the count of Deprecated rows.
    """
    dataset = get_dataset()
    return {
        **dataset.version_block(),
        "components": [
            {
                "component": component,
                "total": len(rows),
                "executable": sum(1 for row in rows if row["Status"] in ("Ready", "Automated")),
                "automated": sum(1 for row in rows if row["Status"] == "Automated"),
                "deprecated": sum(1 for row in rows if row["Status"] == "Deprecated"),
            }
            for component, rows in sorted(dataset.by_component.items())
        ],
    }


@mcp.tool
def list_enum_values() -> dict[str, Any]:
    """List every filterable domain with its allowed values and counts.

    Priority values are returned in rank order (Highest first), which is the order to
    sort or reason about them in — alphabetical order is wrong.
    """
    dataset = get_dataset()
    return {
        **dataset.version_block(),
        "priority_rank_order": dataset.enums["Priority"],
        "domains": {
            domain: [
                {"value": value, "count": dataset.enum_counts[domain][value]}
                for value in values
            ]
            for domain, values in dataset.enums.items()
        },
    }


@mcp.tool
def get_coverage_overview() -> dict[str, Any]:
    """Summarise readiness across all modules: totals split by status and priority."""
    return tcquery.coverage_overview(get_dataset())


@mcp.tool
def search_test_cases(
    components: list[str] | None = None,
    priorities: list[str] | None = None,
    min_priority: str | None = None,
    statuses: list[str] | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    text: str | None = None,
    limit: int = tcquery.DEFAULT_LIMIT,
    offset: int = 0,
    detail: str = "brief",
    sort: str = "priority",
    dedupe_scenarios: bool = False,
) -> dict[str, Any]:
    """Search the suite with any combination of filters. The general-purpose tool.

    All filters are optional and combine with AND. Values are case-insensitive; an
    unknown value fails with the list of valid ones rather than returning nothing.

    Args:
        components: module names, e.g. ["Reports", "Funnels"].
        priorities: exact priorities to include.
        min_priority: least urgent priority to include — "High" means Highest and High.
        statuses: defaults to Ready, Automated and Draft; Deprecated needs asking for.
        test_types: Functional, Negative, UI/UX, API, Boundary, Regression, Security,
            Accessibility, Performance.
        browsers: e.g. ["Chrome 148"].
        devices: desktop, mobile (Android), mobile (iOS), tablet.
        text: space-separated terms, all of which must appear in the summary,
            description, steps or expected result.
        limit: rows to return, default 10, maximum 50.
        offset: rows to skip, for paging.
        detail: "brief" (key, summary, priority, component, type, status),
            "standard" (adds browser, device, labels), or "full" (adds description,
            preconditions and steps as a list).
        sort: priority, issue_key, component, status or test_type.
        dedupe_scenarios: collapse rows that repeat one scenario on another
            browser/device/priority, so the count reflects distinct scenarios.
    """
    return tcquery.search(
        get_dataset(),
        components=components,
        priorities=priorities,
        min_priority=min_priority,
        statuses=statuses,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        text=text,
        limit=limit,
        offset=offset,
        detail=detail,
        sort=sort,
        dedupe_scenarios=dedupe_scenarios,
    )


@mcp.tool
def get_test_case(issue_key: str, detail: str = "full") -> dict[str, Any]:
    """Fetch one test case by its Issue Key (for example VWO-1234), in full detail."""
    response = tcquery.search(get_dataset(), issue_keys=[issue_key], detail=detail, limit=1)
    if not response["results"]:
        raise ValueError(f"no test case found for Issue Key {issue_key!r}")
    return {**response, "results": response["results"][0]}


@mcp.tool
def get_test_cases(
    issue_keys: list[str], detail: str = "standard"
) -> dict[str, Any]:
    """Fetch several test cases by Issue Key, for handoff or export.

    Keeps the order you asked for and reports any keys that do not exist.
    """
    dataset = get_dataset()
    cleaned = [key.strip().upper() for key in issue_keys if key.strip()]
    if not cleaned:
        raise ValueError("issue_keys must contain at least one key")
    if len(cleaned) > tcquery.MAX_LIMIT:
        raise ValueError(
            f"at most {tcquery.MAX_LIMIT} keys per call, got {len(cleaned)}. "
            "Use search_test_cases with offset for bulk work."
        )
    missing = sorted({key for key in cleaned if key not in dataset.by_key})
    known = [key for key in cleaned if key in dataset.by_key]
    if not known:
        raise ValueError(f"none of the requested keys exist: {missing[:10]}")

    response = tcquery.search(dataset, issue_keys=known, detail=detail, limit=len(known), sort="issue_key")
    ordered = sorted(response["results"], key=lambda item: cleaned.index(item["Issue Key"]))
    result: dict[str, Any] = {**response, "results": ordered}
    if missing:
        result["missing_keys"] = missing
        result["missing_count"] = len(missing)
    return result


@mcp.tool
def get_top_test_cases(
    components: list[str] | None = None,
    limit: int = tcquery.DEFAULT_LIMIT,
    min_priority: str | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    detail: str = "brief",
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Answer "what should I run first?" — the priority-ranked cases for a module.

    Orders by priority (Highest > High > Medium > Low), then by Issue Key so the answer
    is stable between calls. Repeats of the same scenario across browsers and devices
    are collapsed, so `limit` counts distinct scenarios rather than duplicated rows.

    Args:
        components: modules to rank, e.g. ["Funnels"]. Omit to rank the whole suite.
        limit: how many cases to return, default 10, maximum 50.
        min_priority: least urgent priority to include.
        test_types: restrict to certain kinds of test.
        browsers: restrict to specific browsers.
        devices: restrict to specific devices.
        detail: "brief", "standard" or "full".
        include_deprecated: include Deprecated rows (they are excluded by default).
    """
    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    return tcquery.search(
        get_dataset(),
        components=components,
        min_priority=min_priority,
        statuses=statuses,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        limit=limit,
        detail=detail,
        sort="priority",
        dedupe_scenarios=True,
    )


@mcp.tool
def get_test_cases_by_priority(
    priority: str | None = None,
    min_priority: str | None = None,
    components: list[str] | None = None,
    test_types: list[str] | None = None,
    limit: int = tcquery.DEFAULT_LIMIT,
    detail: str = "brief",
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Select test cases at a priority, or at that priority and above.

    Pass exactly one of `priority` (that level only) or `min_priority` (that level and
    more urgent). For example min_priority="High" returns Highest and High.

    Args:
        priority: an exact level — Highest, High, Medium or Low.
        min_priority: the least urgent level to include.
        components: restrict to modules.
        test_types: restrict to kinds of test.
        limit: rows to return, default 10, maximum 50.
        detail: "brief", "standard" or "full".
        include_deprecated: include Deprecated rows.
    """
    if bool(priority) == bool(min_priority):
        raise ValueError("pass exactly one of `priority` or `min_priority`")
    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    return tcquery.search(
        get_dataset(),
        priorities=[priority] if priority else None,
        min_priority=min_priority,
        components=components,
        test_types=test_types,
        statuses=statuses,
        limit=limit,
        detail=detail,
        sort="priority",
    )


@mcp.tool
def get_next_test_cases(
    after_issue_key: str,
    components: list[str] | None = None,
    min_priority: str | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    limit: int = tcquery.DEFAULT_LIMIT,
    detail: str = "brief",
) -> dict[str, Any]:
    """Continue a listing from a cursor, without tracking offsets.

    Pass the last Issue Key you received along with the same filters; returns the cases
    that follow it in priority order. The cursor must still match the filters.

    Args:
        after_issue_key: the last key from the previous page.
        components: same filters as the previous call.
        min_priority: same filters as the previous call.
        test_types: same filters as the previous call.
        browsers: same filters as the previous call.
        devices: same filters as the previous call.
        limit: rows to return, default 10, maximum 50.
        detail: "brief", "standard" or "full".
    """
    return tcquery.search_after(
        get_dataset(),
        after_issue_key,
        components=components,
        min_priority=min_priority,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        limit=limit,
        detail=detail,
    )


# ------------------------------------------------------- planning & analysis tools


@mcp.tool
def get_module_summary(component: str, include_deprecated: bool = False) -> dict[str, Any]:
    """Describe one module in depth: composition, automation rate, most urgent cases.

    Use this when asked about a single module and you need more than a count — it breaks
    the module down by priority, status, test type, device and browser, and reports how
    much of it is automated.

    Args:
        component: the module name, e.g. "Reports". Case-insensitive.
        include_deprecated: include Deprecated rows in the breakdown (default False).
    """
    return tcanalysis.module_summary(
        get_dataset(), component=component, include_deprecated=include_deprecated
    )


@mcp.tool
def find_coverage_gaps(
    components: list[str] | None = None,
    dimensions: list[str] | None = None,
    min_cases: int = 1,
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Find missing or thin module-by-dimension combinations.

    A gap is a combination with fewer than `min_cases` cases. With the default min_cases=1
    that means "no test exists at all" — for example a module with no Security or no
    Performance coverage. Raise min_cases to also surface thinly covered areas.

    Args:
        components: modules to check. Omit to check all of them.
        dimensions: which dimensions to check; any of "test_type", "device", "browser".
            Defaults to ["test_type", "device"].
        min_cases: report combinations with fewer than this many cases (default 1).
        include_deprecated: count Deprecated rows as coverage (default False, so gaps
            reflect only tests that can actually be run).
    """
    return tcanalysis.coverage_gaps(
        get_dataset(),
        components=components,
        dimensions=dimensions,
        min_cases=min_cases,
        include_deprecated=include_deprecated,
    )


@mcp.tool
def get_priority_matrix(
    components: list[str] | None = None,
    dimension: str = "priority",
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Cross-tabulate modules against a dimension, with row and column totals.

    Read it as a table: one row per module, one column per value, plus totals. Useful for
    seeing whether urgency is spread sensibly across modules.

    Args:
        components: modules to include. Omit for all.
        dimension: "priority" (default), "status", "test_type", "device" or "browser".
        include_deprecated: include Deprecated rows (default False).
    """
    return tcanalysis.priority_matrix(
        get_dataset(), components=components, dimension=dimension,
        include_deprecated=include_deprecated,
    )


@mcp.tool
def find_duplicate_scenarios(
    components: list[str] | None = None,
    min_group_size: int = 2,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Find cases that describe the identical scenario, for consolidation.

    Two rows are duplicates only when Summary, Steps and Expected Result all match — the
    same test run on another browser, device or priority. Each group reports how many rows
    it holds, the keys involved, and which attributes vary between them.

    Deprecated rows are included here on purpose: an old deprecated row shadowing a live
    one is exactly the redundancy worth finding. (The read tools exclude Deprecated.)

    Args:
        components: restrict to modules. Omit for the whole suite.
        min_group_size: minimum rows per group to report (default 2).
        limit: how many groups to return (default 20).
        offset: groups to skip, for paging.
    """
    return tcanalysis.duplicate_scenarios(
        get_dataset(), components=components, min_group_size=min_group_size,
        limit=limit, offset=offset,
    )


@mcp.tool
def sample_test_cases(
    size: int = 10,
    seed: int = 42,
    stratify_by: str | None = None,
    detail: str = "standard",
    include_deprecated: bool = False,
    components: list[str] | None = None,
    priorities: list[str] | None = None,
    min_priority: str | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Draw a reproducible random sample for exploratory or spot-check testing.

    Seeded, so the same arguments always return the same cases — a spot check can be
    repeated or handed to a colleague and produce the identical list.

    Args:
        size: how many cases to sample (default 10, maximum 50).
        seed: random seed; change it for a different sample, keep it to repeat one.
        stratify_by: spread the sample evenly across "component", "priority",
            "test_type", "device" or "status". Omit for a plain random sample.
        detail: "brief", "standard" (default) or "full".
        include_deprecated: include Deprecated rows (default False).
        components: restrict the population. Other filters behave as in search_test_cases.
    """
    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    return tcanalysis.sample_cases(
        get_dataset(),
        size=size,
        seed=seed,
        stratify_by=stratify_by,
        detail=detail,
        statuses=statuses,
        components=components,
        priorities=priorities,
        min_priority=min_priority,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        text=text,
    )


@mcp.tool
def build_test_suite(
    target_size: int = 40,
    components: list[str] | None = None,
    priority_mix: dict[str, float] | None = None,
    test_types: list[str] | None = None,
    browsers: list[str] | None = None,
    devices: list[str] | None = None,
    dedupe_scenarios: bool = True,
    include_deprecated: bool = False,
    backfill: bool = True,
    detail: str = "brief",
) -> dict[str, Any]:
    """Compose a regression suite of a target size, honouring a requested priority mix.

    Selection is deterministic — most urgent first, then by Issue Key — so the same request
    always yields the same suite. The response reports achieved-versus-requested per
    priority, the resulting composition, and any shortfall, rather than quietly returning a
    different size than you asked for.

    Args:
        target_size: how many cases the suite should contain (default 40, maximum 200).
        components: limit the suite to these modules.
        priority_mix: relative weights per priority, e.g. {"Highest": 3, "High": 2,
            "Medium": 1}. Weights are normalised, so they need not sum to 1. Omit for an
            even split across the four priorities.
        test_types: restrict to certain kinds of test.
        browsers: restrict to specific browsers.
        devices: restrict to specific devices.
        dedupe_scenarios: count a scenario once rather than once per browser/device
            (default True — a suite otherwise wastes slots on the same test).
        include_deprecated: allow Deprecated rows (default False).
        backfill: when a priority cannot fill its quota, top up from the rest of the pool
            to still reach target_size (default True).
        detail: "brief" (default), "standard" or "full" for the returned cases.
    """
    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    return tcanalysis.build_suite(
        get_dataset(),
        target_size=target_size,
        components=components,
        priority_mix=priority_mix,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        dedupe_scenarios=dedupe_scenarios,
        include_deprecated=include_deprecated,
        backfill=backfill,
        detail=detail,
    )


@mcp.tool
def compare_test_sets(
    left: dict[str, Any],
    right: dict[str, Any],
    detail: str = "brief",
    limit: int = 25,
) -> dict[str, Any]:
    """Diff two sets of cases: what is only in one side, what they share.

    Typically used to compare two modules, or two releases' key lists. Each side is a
    filter object using the same filter names as search_test_cases.

    Args:
        left: a filter object, e.g. {"components": ["Reports"]} or
            {"issue_keys": ["VWO-1001", "VWO-1002"]}. Valid keys: components, priorities,
            min_priority, statuses, test_types, browsers, devices, issue_keys, text.
        right: the other filter object, same shape.
        detail: "brief" (default), "standard" or "full".
        limit: how many keys to list per section (default 25).

    Example:
        compare_test_sets({"components": ["Reports"]}, {"components": ["Funnels"]})
        answers "how much do the Reports and Funnels suites overlap?"
    """
    return tcanalysis.compare_sets(
        get_dataset(), left=left, right=right, detail=detail, limit=limit
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="TestCreator MCP server (read-only)")
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default=os.environ.get("TC_TRANSPORT", "stdio"),
        help="stdio for a local MCP client (default), http to share on the network",
    )
    parser.add_argument("--host", default=os.environ.get("TC_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("TC_PORT", "8765")))
    parser.add_argument("--csv", default=None, help="override the CSV path")
    arguments = parser.parse_args()

    if arguments.csv:
        os.environ["TC_CSV_PATH"] = arguments.csv

    dataset = get_dataset(force=True)
    LOGGER.info(
        "ready: %s rows, %s components, data_version=%s, transport=%s",
        dataset.rows,
        len(dataset.enums["Component"]),
        dataset.data_version,
        arguments.transport,
    )

    if arguments.transport == "http":
        mcp.run(transport="http", host=arguments.host, port=arguments.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
