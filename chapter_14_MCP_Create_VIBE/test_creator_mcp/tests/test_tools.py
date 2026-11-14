"""Smoke tests: load the real CSV and call the tools through the MCP protocol.

These assert against facts measured from the actual data, so a regenerated or truncated
CSV fails here rather than silently changing answers.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastmcp import Client  # noqa: E402

import server  # noqa: E402
import tcdata  # noqa: E402
import tcquery  # noqa: E402

EXPECTED_ROWS = 5000
EXPECTED_COMPONENTS = 17
EXPECTED_SCENARIOS = 4534
EXPECTED_REPEATED_GROUPS = 439
EXPECTED_DEPRECATED = 415
EXPECTED_TOOLS = 18


def call(name: str, arguments: dict | None = None) -> dict:
    """Call a tool over the real MCP protocol (in-memory transport)."""

    async def run() -> dict:
        async with Client(server.mcp) as client:
            result = await client.call_tool(name, arguments or {})
            payload = getattr(result, "data", result)
            if isinstance(payload, str):
                return json.loads(payload)
            return payload

    return asyncio.run(run())


def expect_error(name: str, arguments: dict | None = None) -> str:
    """Assert a tool rejects its input, and return the message (FastMCP raises)."""
    try:
        call(name, arguments)
    except Exception as failure:  # noqa: BLE001
        return str(failure)
    raise AssertionError(f"{name} should have rejected {arguments!r}")


def test_dataset_contract() -> None:
    dataset = tcdata.load()
    assert dataset.rows == EXPECTED_ROWS
    assert len(dataset.enums["Component"]) == EXPECTED_COMPONENTS
    assert len(dataset.scenarios) == EXPECTED_SCENARIOS
    assert sum(1 for group in dataset.scenarios.values() if len(group) > 1) == EXPECTED_REPEATED_GROUPS
    assert dataset.enum_counts["Status"]["Deprecated"] == EXPECTED_DEPRECATED
    assert len(dataset.by_key) == EXPECTED_ROWS


def test_priority_rank_is_not_alphabetical() -> None:
    dataset = tcdata.load()
    assert dataset.enums["Priority"] == ["Highest", "High", "Medium", "Low"]
    assert dataset.enums["Priority"] != sorted(dataset.enums["Priority"])
    # records are stored in rank order, so the most urgent row is first
    assert dataset.records[0]["Priority"] == "Highest"
    assert dataset.records[-1]["Priority"] == "Low"


def test_tools_are_registered_and_read_only() -> None:
    async def run() -> list[str]:
        async with Client(server.mcp) as client:
            tools = await client.list_tools()
            return [tool.name for tool in tools]

    names = asyncio.run(run())
    assert len(names) >= EXPECTED_TOOLS, names
    for expected in (
        "describe_dataset",
        "search_test_cases",
        "get_top_test_cases",
        "get_test_case",
        "get_test_cases",
        "get_next_test_cases",
        "get_test_cases_by_priority",
        "get_field_reference",
        "list_components",
        "list_enum_values",
        "get_coverage_overview",
        "get_module_summary",
        "find_coverage_gaps",
        "get_priority_matrix",
        "find_duplicate_scenarios",
        "sample_test_cases",
        "build_test_suite",
        "compare_test_sets",
    ):
        assert expected in names, f"{expected} missing from {names}"

    mutating = [name for name in names if any(word in name for word in ("append", "update", "delete", "write", "set_"))]
    assert not mutating, f"read-only server exposed mutating tool(s): {mutating}"


def test_describe_dataset() -> None:
    info = call("describe_dataset")
    assert info["rows"] == EXPECTED_ROWS
    assert info["distinct_scenarios"] == EXPECTED_SCENARIOS
    assert info["repeated_scenarios"] == EXPECTED_REPEATED_GROUPS
    assert info["read_only"] is True
    assert info["priorities_in_rank_order"] == ["Highest", "High", "Medium", "Low"]


def test_search_excludes_deprecated_by_default() -> None:
    response = call("search_test_cases", {"components": ["Reports"], "limit": 50, "detail": "standard"})
    assert response["results"]
    assert "Deprecated" not in {row["Status"] for row in response["results"]}
    assert "Deprecated" not in response["filters"]["statuses"]

    explicit = call(
        "search_test_cases",
        {"components": ["Reports"], "statuses": ["Deprecated"], "limit": 5, "detail": "standard"},
    )
    assert explicit["results"] and all(row["Status"] == "Deprecated" for row in explicit["results"])


def test_unknown_value_fails_loudly() -> None:
    try:
        call("search_test_cases", {"components": ["Nope"]})
    except Exception as failure:  # noqa: BLE001
        message = str(failure)
        assert "Nope" in message, message
        assert "Reports" in message, f"error should list valid values: {message}"
    else:
        raise AssertionError("an unknown component must not return an empty result silently")


def test_limit_is_capped() -> None:
    response = call("search_test_cases", {"limit": 1000})
    assert response["limit"] == tcquery.MAX_LIMIT
    assert response["returned"] <= tcquery.MAX_LIMIT
    assert any("clamped" in note for note in response.get("notes", [])), response.get("notes")


def test_top_test_cases_is_ranked_and_deduplicated() -> None:
    response = call("get_top_test_cases", {"components": ["Funnels"], "limit": 10})
    assert len(response["results"]) == 10
    ranks = [tcdata.PRIORITY_RANK[row["Priority"]] for row in response["results"]]
    assert ranks == sorted(ranks), ranks
    assert response["filters"]["dedupe_scenarios"] is True

    rows_for_module = sum(1 for row in tcdata.load().records if row["Component"] == "Funnels")
    assert response["matched"] < rows_for_module, "dedupe should reduce the count below the raw row count"
    assert any("collapsed" in note for note in response.get("notes", []))


def test_get_test_case_and_batch() -> None:
    single = call("get_test_case", {"issue_key": "VWO-1001"})
    assert single["results"]["Issue Key"] == "VWO-1001"
    assert isinstance(single["results"]["Steps"], list)
    assert len(single["results"]["Steps"]) >= 3

    batch = call("get_test_cases", {"issue_keys": ["VWO-1003", "VWO-1001"]})
    assert [row["Issue Key"] for row in batch["results"]] == ["VWO-1003", "VWO-1001"]

    with_missing = call("get_test_cases", {"issue_keys": ["VWO-1001", "VWO-9999"]})
    assert with_missing["missing_keys"] == ["VWO-9999"]
    assert len(with_missing["results"]) == 1


def test_cursor_paging_has_no_gaps_or_repeats() -> None:
    first = call("get_top_test_cases", {"components": ["Surveys"], "limit": 5})
    keys = [row["Issue Key"] for row in first["results"]]
    assert len(keys) == 5

    for _ in range(3):
        page = call(
            "get_next_test_cases",
            {"after_issue_key": keys[-1], "components": ["Surveys"], "limit": 5},
        )
        next_keys = [row["Issue Key"] for row in page["results"]]
        assert next_keys, "paging stopped early"
        assert not set(next_keys) & set(keys), "paging repeated a row"
        keys.extend(next_keys)

    assert len(keys) == len(set(keys))


def test_by_priority_requires_exactly_one_argument() -> None:
    try:
        call("get_test_cases_by_priority", {"priority": "High", "min_priority": "Medium"})
    except Exception as failure:  # noqa: BLE001
        assert "exactly one" in str(failure), str(failure)
    else:
        raise AssertionError("passing both priority and min_priority must be rejected")

    above = call("get_test_cases_by_priority", {"min_priority": "High", "limit": 20, "detail": "standard"})
    assert above["results"]
    assert {row["Priority"] for row in above["results"]} <= {"Highest", "High"}


def test_data_version_is_stable_and_in_every_response() -> None:
    first = call("describe_dataset")["data_version"]
    second = call("describe_dataset")["data_version"]
    assert first == second
    assert str(EXPECTED_ROWS) in first
    assert call("search_test_cases", {"limit": 1})["data_version"] == first
    assert call("list_components")["data_version"] == first


def test_responses_do_not_leak_local_paths() -> None:
    """A shared server must not hand out the host's filesystem layout."""
    for name, args in (
        ("describe_dataset", {}),
        ("list_components", {}),
        ("search_test_cases", {"limit": 1}),
        ("get_module_summary", {"component": "Reports"}),
        ("build_test_suite", {"target_size": 5}),
    ):
        payload = call(name, args)
        assert "/" not in payload["source"] and "\\" not in payload["source"], payload["source"]
        assert payload["source"].endswith(".csv")
        assert "source_path" not in payload


# ------------------------------------------------------------- phase 2: analysis


def test_module_summary() -> None:
    summary = call("get_module_summary", {"component": "funnels"})
    assert summary["component"] == "Funnels"
    assert summary["total"] == sum(summary["by_status"].values())
    assert summary["total"] == sum(summary["by_priority"].values())
    assert 0.0 <= summary["automation_rate"] <= 1.0
    assert len(summary["highest_priority_cases"]) == 5
    assert summary["highest_priority_cases"][0]["Issue Key"].startswith("VWO-")

    message = expect_error("get_module_summary", {"component": "Nope"})
    assert "Nope" in message and "Reports" in message


def test_coverage_gaps_finds_real_holes() -> None:
    gaps = call("find_coverage_gaps", {})
    assert gaps["gap_count"] == 0, "every module x type/device exists in this dataset"

    thin = call("find_coverage_gaps", {"min_cases": 60})
    assert thin["gap_count"] > 0, "raising the threshold must surface thin coverage"
    assert all(item["cases"] < 60 for item in thin["gaps"])
    assert {"test_type", "device"} == set(thin["dimensions"])

    bad = expect_error("find_coverage_gaps", {"dimensions": ["nope"]})
    assert "nope" in bad


def test_priority_matrix_is_a_consistent_table() -> None:
    matrix = call("get_priority_matrix", {})
    assert matrix["dimension"] == "priority"
    assert matrix["columns"] == ["Highest", "High", "Medium", "Low"]
    assert matrix["grand_total"] == matrix["column_totals"]["Highest"] + matrix["column_totals"]["High"] + \
        matrix["column_totals"]["Medium"] + matrix["column_totals"]["Low"]
    assert sum(row["total"] for row in matrix["rows"]) == matrix["grand_total"]

    by_device = call("get_priority_matrix", {"dimension": "device"})
    assert "desktop" in by_device["columns"]


def test_duplicate_scenarios_matches_the_profiling() -> None:
    groups = call("find_duplicate_scenarios", {"limit": 50})
    assert groups["duplicate_group_count"] == EXPECTED_REPEATED_GROUPS
    assert groups["redundant_row_count"] == EXPECTED_ROWS - EXPECTED_SCENARIOS
    assert all(group["rows"] >= 2 for group in groups["groups"])
    biggest = groups["groups"][0]
    assert biggest["rows"] >= 2
    assert len(biggest["issue_keys"]) == biggest["rows"]
    assert any(group["has_deprecated"] for group in groups["groups"]), \
        "deprecated shadow copies are the point of this tool"


def test_sample_is_reproducible_and_bounded() -> None:
    first = call("sample_test_cases", {"size": 8, "seed": 7})
    again = call("sample_test_cases", {"size": 8, "seed": 7})
    assert [row["Issue Key"] for row in first["results"]] == [row["Issue Key"] for row in again["results"]]

    different = call("sample_test_cases", {"size": 8, "seed": 8})
    assert [row["Issue Key"] for row in different["results"]] != [row["Issue Key"] for row in first["results"]]

    stratified = call("sample_test_cases", {"size": 12, "stratify_by": "component", "seed": 1})
    assert len(stratified["sampled_distribution"]) > 1

    capped = expect_error("sample_test_cases", {"size": 500})
    assert "at most" in capped


def test_build_test_suite_hits_the_target_and_reports_honestly() -> None:
    suite = call("build_test_suite", {"target_size": 30, "components": ["Reports"]})
    assert suite["selected_count"] == 30
    assert suite["met_target"] is True
    assert len(suite["issue_keys"]) == 30 == len(set(suite["issue_keys"]))
    assert sum(suite["achieved_per_priority"].values()) == 30
    assert suite["dedupe_scenarios"] is True

    mixed = call(
        "build_test_suite",
        {"target_size": 20, "priority_mix": {"Highest": 3, "High": 1}, "components": ["Reports"]},
    )
    assert set(mixed["requested_per_priority"]) == {"Highest", "High"}, \
        mixed["requested_per_priority"]
    assert mixed["achieved_per_priority"]["Highest"] > mixed["achieved_per_priority"]["High"]
    assert sum(mixed["achieved_per_priority"].values()) == 20

    no_backfill = call(
        "build_test_suite",
        {"target_size": 20, "priority_mix": {"Highest": 1}, "components": ["Reports"],
         "backfill": False},
    )
    assert set(no_backfill["achieved_per_priority"].keys()) <= {"Highest"}
    assert no_backfill["selected_count"] <= 20

    reproducible = call("build_test_suite", {"target_size": 30, "components": ["Reports"]})
    assert reproducible["issue_keys"] == suite["issue_keys"]

    too_big = expect_error("build_test_suite", {"target_size": 9999})
    assert "at most" in too_big


def test_compare_test_sets_diff() -> None:
    diff = call(
        "compare_test_sets",
        {"left": {"components": ["Reports"]}, "right": {"components": ["Funnels"]}},
    )
    assert diff["overlap_count"] == 0, "Reports and Funnels are disjoint modules"
    assert diff["only_left_count"] == diff["left"]["count"]
    assert diff["only_right_count"] == diff["right"]["count"]
    assert diff["jaccard_similarity"] == 0.0

    same = call(
        "compare_test_sets",
        {"left": {"components": ["Reports"]}, "right": {"components": ["Reports"]}},
    )
    assert same["overlap_count"] == same["left"]["count"]
    assert same["jaccard_similarity"] == 1.0

    keys = call("compare_test_sets",
                {"left": {"issue_keys": ["VWO-1001", "VWO-1002"]},
                 "right": {"issue_keys": ["VWO-1002", "VWO-1003"]}})
    assert keys["only_left_count"] == 1
    assert keys["only_right_count"] == 1
    assert keys["overlap_keys"] == ["VWO-1002"]

    rejected = expect_error(
        "compare_test_sets",
        {"left": {"bogus": 1}, "right": {"components": ["Reports"]}},
    )
    assert "bogus" in rejected and "Valid keys" in rejected
