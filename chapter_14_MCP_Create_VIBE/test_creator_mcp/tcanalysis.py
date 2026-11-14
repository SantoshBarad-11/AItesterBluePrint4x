"""Phase 2 analysis: coverage, duplication, sampling, suite planning, set comparison.

These tools answer planning questions rather than "give me rows": what is missing, what is
redundant, and what should be in the next regression run.

Everything here funnels through :func:`tcquery.collect`, so filters behave identically to
Phase 1 tools, and every result is deterministic - no clock, no unseeded randomness - so
two calls with the same arguments agree.
"""

from __future__ import annotations

import random
from typing import Any

import tcquery
from tcdata import PRIORITY_RANK, Dataset

GAP_DIMENSIONS = ("test_type", "device", "browser")
MATRIX_DIMENSIONS = ("priority", "status", "test_type", "device", "browser")
STRATA = ("component", "priority", "test_type", "device", "status")

# Filter keys accepted inside compare_test_sets' left/right objects.
COMPARE_FILTER_KEYS = (
    "components",
    "priorities",
    "min_priority",
    "statuses",
    "test_types",
    "browsers",
    "devices",
    "issue_keys",
    "text",
)

_DIMENSION_FIELD = {
    "priority": "Priority",
    "status": "Status",
    "test_type": "Test Type",
    "device": "Device",
    "browser": "Browser",
    "component": "Component",
}


def _counts(rows: list[dict[str, Any]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row[field]] = counts.get(row[field], 0) + 1
    return dict(sorted(counts.items()))


def _priority_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = _counts(rows, "Priority")
    return {priority: counts.get(priority, 0) for priority in PRIORITY_RANK if counts.get(priority)}


def module_summary(
    dataset: Dataset,
    *,
    component: str,
    detail: str = "standard",
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """One module in depth: composition, automation rate and its most urgent cases."""
    resolved = tcquery.canonical_values(dataset, "Component", [component])
    if not resolved:
        raise ValueError("component must be one of: " + ", ".join(dataset.enums["Component"]))
    name = resolved[0]

    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    rows, notes, applied = tcquery.collect(dataset, components=[name], statuses=statuses)

    executable = [row for row in rows if row["Status"] in ("Ready", "Automated")]
    automated = [row for row in rows if row["Status"] == "Automated"]
    top = rows[:5]

    response: dict[str, Any] = {
        **dataset.version_block(),
        "component": name,
        "total": len(rows),
        "executable": len(executable),
        "automated": len(automated),
        "automation_rate": round(len(automated) / len(rows), 3) if rows else 0.0,
        "by_priority": _priority_counts(rows),
        "by_status": _counts(rows, "Status"),
        "by_test_type": _counts(rows, "Test Type"),
        "by_device": _counts(rows, "Device"),
        "by_browser": _counts(rows, "Browser"),
        "distinct_scenarios": len({row["scenario_key"] for row in rows}),
        "highest_priority_cases": [
            {"Issue Key": row["Issue Key"], "Priority": row["Priority"], "Status": row["Status"],
             "Test Type": row["Test Type"], "Summary": row["Summary"]}
            for row in top
        ],
        "filters": {**applied, "detail": detail},
    }
    if notes:
        response["notes"] = notes
    return response


def coverage_gaps(
    dataset: Dataset,
    *,
    components: list[str] | None = None,
    dimensions: list[str] | None = None,
    min_cases: int = 1,
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Find missing or thin module-by-dimension combinations.

    A gap is a combination with fewer than `min_cases` cases. With min_cases=1 that means
    "no test exists at all"; raise it to also surface thinly covered areas.
    """
    if min_cases < 0:
        raise ValueError("min_cases must be zero or greater")
    wanted_dimensions = [str(item).strip().lower() for item in (dimensions or ["test_type", "device"])]
    unknown = [item for item in wanted_dimensions if item not in GAP_DIMENSIONS]
    if unknown:
        raise ValueError(f"unknown dimension(s) {unknown}. Valid: {list(GAP_DIMENSIONS)}")

    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    rows, notes, applied = tcquery.collect(dataset, components=components, statuses=statuses)

    by_component: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_component.setdefault(row["Component"], []).append(row)
    present_components = sorted(by_component) or sorted(dataset.enums["Component"])

    gaps: list[dict[str, Any]] = []
    matrices: dict[str, dict[str, dict[str, int]]] = {}
    for dimension in wanted_dimensions:
        field = _DIMENSION_FIELD[dimension]
        matrix: dict[str, dict[str, int]] = {}
        for component in present_components:
            counts = _counts(by_component.get(component, []), field)
            matrix[component] = counts
            for value, count in counts.items():
                if count < min_cases:
                    gaps.append({"component": component, "dimension": dimension,
                                 "value": value, "cases": count})
        matrices[dimension] = matrix

    totals = dataset.enums
    response: dict[str, Any] = {
        **dataset.version_block(),
        "min_cases": min_cases,
        "dimensions": wanted_dimensions,
        "gap_count": len(gaps),
        "gaps": sorted(gaps, key=lambda item: (item["dimension"], item["component"], item["value"])),
        "component_matrix": matrices,
        "known_values": {dimension: list(totals[_DIMENSION_FIELD[dimension]]) for dimension in wanted_dimensions},
        "checked_cases": len(rows),
        "filters": applied,
    }
    if notes:
        response["notes"] = notes
    return response


def priority_matrix(
    dataset: Dataset,
    *,
    components: list[str] | None = None,
    dimension: str = "priority",
    include_deprecated: bool = False,
) -> dict[str, Any]:
    """Cross-tabulate modules against a dimension, with row and column totals."""
    key = str(dimension).strip().lower()
    if key not in MATRIX_DIMENSIONS:
        raise ValueError(f"dimension must be one of {list(MATRIX_DIMENSIONS)}, got {dimension!r}")
    field = _DIMENSION_FIELD[key]

    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    rows, notes, applied = tcquery.collect(dataset, components=components, statuses=statuses)

    by_component: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_component.setdefault(row["Component"], []).append(row)

    if key == "priority":
        column_values = list(dataset.enums["Priority"])
    else:
        column_values = sorted({row[field] for row in rows})

    table: list[dict[str, Any]] = []
    column_totals = dict.fromkeys(column_values, 0)
    for component in sorted(by_component):
        counts = _counts(by_component[component], field)
        row = {"component": component, "total": len(by_component[component])}
        for value in column_values:
            row[value] = counts.get(value, 0)
            column_totals[value] += counts.get(value, 0)
        table.append(row)

    response: dict[str, Any] = {
        **dataset.version_block(),
        "dimension": key,
        "columns": column_values,
        "column_totals": column_totals,
        "grand_total": sum(column_totals.values()),
        "rows": table,
        "filters": applied,
    }
    if notes:
        response["notes"] = notes
    return response


def duplicate_scenarios(
    dataset: Dataset,
    *,
    components: list[str] | None = None,
    min_group_size: int = 2,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Group cases that describe the identical scenario.

    Redundancy is judged on Summary + Steps + Expected Result together, so two rows are
    duplicates only when they are genuinely the same test run on different browsers,
    devices or priorities - usually one automated copy and one older manual copy.

    Deprecated rows ARE included by default here: an old deprecated row shadowing a live
    one is exactly the redundancy this tool exists to reveal.
    """
    if min_group_size < 2:
        raise ValueError("min_group_size must be at least 2")
    if limit < 1:
        raise ValueError("limit must be a positive integer")

    wanted = tcquery.canonical_values(dataset, "Component", components)
    groups: list[dict[str, Any]] = []
    for key, members in dataset.scenarios.items():
        if len(members) < min_group_size:
            continue
        if wanted and not any(member["Component"] in wanted for member in members):
            continue
        varies: dict[str, list[str]] = {}
        for field in ("Priority", "Status", "Browser", "Device"):
            values = sorted({member[field] for member in members})
            if len(values) > 1:
                varies[field] = values
        groups.append(
            {
                "scenario_key": key,
                "component": members[0]["Component"],
                "test_type": members[0]["Test Type"],
                "summary": members[0]["Summary"],
                "rows": len(members),
                "issue_keys": [member["Issue Key"] for member in members],
                "varies_by": varies,
                "statuses": sorted({member["Status"] for member in members}),
                "has_deprecated": any(member["Status"] == "Deprecated" for member in members),
                "all_automated": all(member["Status"] == "Automated" for member in members),
            }
        )

    groups.sort(key=lambda item: (-item["rows"], item["scenario_key"]))
    total = len(groups)
    page = groups[offset : offset + limit]

    redundant_rows = sum(group["rows"] - 1 for group in groups)
    response: dict[str, Any] = {
        **dataset.version_block(),
        "duplicate_group_count": total,
        "redundant_row_count": redundant_rows,
        "returned": len(page),
        "offset": offset,
        "truncated": offset + len(page) < total,
        "groups": page,
        "definition": "same Summary + Steps + Expected Result",
        "filters": {"components": wanted or None},
    }
    if offset + len(page) < total:
        response["notes"] = [f"{total - offset - len(page)} more group(s); raise offset"]
    return response


def sample_cases(
    dataset: Dataset,
    *,
    size: int = 10,
    seed: int = 42,
    stratify_by: str | None = None,
    detail: str = "standard",
    statuses: list[str] | None = None,
    **filters: Any,
) -> dict[str, Any]:
    """Draw a reproducible random sample, optionally spread across a stratum.

    Seeded, so the same seed and filters always return the same cases - a spot check can
    be repeated or handed to someone else and produce the same answer.
    """
    if size < 1:
        raise ValueError("size must be a positive integer")
    if size > tcquery.MAX_LIMIT:
        raise ValueError(f"size must be at most {tcquery.MAX_LIMIT}")
    if stratify_by is not None:
        stratum = str(stratify_by).strip().lower()
        if stratum not in STRATA:
            raise ValueError(f"stratify_by must be one of {list(STRATA)} or None")
    else:
        stratum = None

    rows, notes, applied = tcquery.collect(dataset, statuses=statuses, **filters)
    generator = random.Random(seed)

    selected: list[dict[str, Any]] = []
    if stratum is None:
        selected = generator.sample(rows, min(size, len(rows)))
    else:
        field = _DIMENSION_FIELD[stratum]
        buckets: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            buckets.setdefault(row[field], []).append(row)
        keys = sorted(buckets)
        base, extra = divmod(size, len(keys)) if keys else (0, 0)
        for index, bucket_key in enumerate(keys):
            quota = base + (1 if index < extra else 0)
            pool = buckets[bucket_key]
            selected.extend(generator.sample(pool, min(quota, len(pool))))

    selected.sort(key=lambda row: (row["priority_rank"], row["key_number"]))

    response: dict[str, Any] = {
        **dataset.version_block(),
        "requested": size,
        "returned": len(selected),
        "seed": seed,
        "stratify_by": stratum,
        "population": len(rows),
        "sampled_distribution": _counts(selected, "Component") if stratum else _counts(selected, "Priority"),
        "population_distribution": _counts(rows, "Component") if stratum else _counts(rows, "Priority"),
        "results": [tcquery.project(row, detail) for row in selected],
        "filters": {**applied, "detail": detail},
    }
    if len(selected) < size:
        notes.append(f"population had only {len(rows)} case(s) available for a sample of {size}")
    if notes:
        response["notes"] = notes
    return response


def _allocate(target: int, mix: dict[str, float]) -> dict[str, int]:
    """Split a target across priorities by weight, largest-remainder so it sums exactly."""
    total_weight = sum(mix.values())
    if total_weight <= 0:
        raise ValueError("priority_mix weights must be positive")
    exact = {priority: (weight / total_weight) * target for priority, weight in mix.items()}
    quotas = {priority: int(value) for priority, value in exact.items()}
    remainder = target - sum(quotas.values())
    order = sorted(exact, key=lambda priority: (-(exact[priority] - quotas[priority]), PRIORITY_RANK[priority]))
    for priority in order[:remainder]:
        quotas[priority] += 1
    return quotas


def build_suite(
    dataset: Dataset,
    *,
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
    """Compose a regression suite of a target size, with a requested priority mix.

    Selection is deterministic: the most urgent case first, then by Issue Key, so the same
    request always yields the same suite. Reports achieved-versus-requested per priority
    and any shortfall rather than silently returning a different size.
    """
    if target_size < 1:
        raise ValueError("target_size must be a positive integer")
    if target_size > 200:
        raise ValueError("target_size must be at most 200 (this returns keys, not rows)")

    if priority_mix:
        resolved_mix: dict[str, float] = {}
        for priority, weight in priority_mix.items():
            name = tcquery.canonical_values(dataset, "Priority", [priority])[0]
            if not isinstance(weight, (int, float)) or isinstance(weight, bool) or weight < 0:
                raise ValueError(f"priority_mix[{priority!r}] must be a non-negative number")
            resolved_mix[name] = float(weight)
        if not any(resolved_mix.values()):
            raise ValueError("priority_mix must contain at least one positive weight")
    else:
        resolved_mix = {priority: 1.0 for priority in dataset.enums["Priority"]}

    statuses = ["Ready", "Automated", "Draft", "Deprecated"] if include_deprecated else None
    rows, notes, applied = tcquery.collect(
        dataset,
        components=components,
        test_types=test_types,
        browsers=browsers,
        devices=devices,
        statuses=statuses,
        dedupe_scenarios=dedupe_scenarios,
    )

    by_priority: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_priority.setdefault(row["Priority"], []).append(row)

    quotas = _allocate(target_size, resolved_mix)
    selected: list[dict[str, Any]] = []
    requested: dict[str, int] = {}
    achieved: dict[str, int] = {}
    shortfall: dict[str, int] = {}

    for priority in sorted(quotas, key=lambda item: PRIORITY_RANK[item]):
        quota = quotas[priority]
        pool = by_priority.get(priority, [])
        take = pool[:quota]
        selected.extend(take)
        requested[priority] = quota
        achieved[priority] = len(take)
        if len(take) < quota:
            shortfall[priority] = quota - len(take)

    filled_from = "requested priority mix"
    if backfill and shortfall and len(selected) < target_size:
        chosen = {row["Issue Key"] for row in selected}
        for row in rows:
            if len(selected) >= target_size:
                break
            if row["Issue Key"] not in chosen:
                selected.append(row)
                chosen.add(row["Issue Key"])
        filled_from = "priority mix, then backfilled across priorities"

    selected.sort(key=lambda row: (row["priority_rank"], row["key_number"]))
    achieved_final = _priority_counts(selected)

    response: dict[str, Any] = {
        **dataset.version_block(),
        "target_size": target_size,
        "selected_count": len(selected),
        "met_target": len(selected) == target_size,
        "requested_priority_mix": resolved_mix,
        "requested_per_priority": requested,
        "achieved_per_priority": achieved_final,
        "shortfall_per_priority": shortfall,
        "allocation": filled_from,
        "dedupe_scenarios": dedupe_scenarios,
        "pool_size": len(rows),
        "composition": {
            "by_component": _counts(selected, "Component"),
            "by_test_type": _counts(selected, "Test Type"),
            "by_status": _counts(selected, "Status"),
            "by_device": _counts(selected, "Device"),
        },
        "issue_keys": [row["Issue Key"] for row in selected],
        "results": [tcquery.project(row, detail) for row in selected],
        "filters": {**applied, "detail": detail},
    }
    if len(selected) < target_size:
        notes.append(
            f"pool only had {len(rows)} case(s); returned {len(selected)} of {target_size}. "
            "Widen filters or relax the priority mix."
        )
    if shortfall:
        notes.append(f"could not fill: {shortfall}")
    if notes:
        response["notes"] = notes
    return response


def _resolve_side(dataset: Dataset, side: dict[str, Any], label: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(side, dict) or not side:
        raise ValueError(f"{label} must be a non-empty object such as {{\"components\": [\"Reports\"]}}")
    unknown = [key for key in side if key not in COMPARE_FILTER_KEYS]
    if unknown:
        raise ValueError(
            f"unknown key(s) in {label}: {unknown}. Valid keys: {list(COMPARE_FILTER_KEYS)}"
        )
    rows, _notes, applied = tcquery.collect(dataset, **side)
    return rows, applied


def compare_sets(
    dataset: Dataset,
    *,
    left: dict[str, Any],
    right: dict[str, Any],
    detail: str = "brief",
    limit: int = 25,
) -> dict[str, Any]:
    """Diff two sets of cases - typically two modules, or two releases' key lists.

    Each side is a filter object, e.g. {"components": ["Reports"]} or
    {"issue_keys": ["VWO-1001", "VWO-1002"]}. Reports what is only in one side and what
    overlaps, which is how a release-to-release regression delta is read.
    """
    if limit < 1:
        raise ValueError("limit must be a positive integer")

    left_rows, left_applied = _resolve_side(dataset, left, "left")
    right_rows, right_applied = _resolve_side(dataset, right, "right")

    left_map = {row["Issue Key"]: row for row in left_rows}
    right_map = {row["Issue Key"]: row for row in right_rows}
    only_left = sorted(set(left_map) - set(right_map), key=lambda key: left_map[key]["key_number"])
    only_right = sorted(set(right_map) - set(left_map), key=lambda key: right_map[key]["key_number"])
    shared = sorted(set(left_map) & set(right_map), key=lambda key: left_map[key]["key_number"])

    union = len(shared) + len(only_left) + len(only_right)

    def pack(keys: list[str], source: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return [tcquery.project(source[key], detail) for key in keys[:limit]]

    return {
        **dataset.version_block(),
        "left": {"filters": left_applied, "count": len(left_rows)},
        "right": {"filters": right_applied, "count": len(right_rows)},
        "overlap_count": len(shared),
        "only_left_count": len(only_left),
        "only_right_count": len(only_right),
        "union_count": union,
        "jaccard_similarity": round(len(shared) / union, 3) if union else 0.0,
        "only_left": pack(only_left, left_map),
        "only_right": pack(only_right, right_map),
        "overlap_keys": shared[:limit],
        "truncated": any(len(keys) > limit for keys in (only_left, only_right, shared)),
        "detail": detail,
    }
