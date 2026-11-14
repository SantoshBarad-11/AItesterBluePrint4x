"""Live demonstration of the Phase 2 analysis tools, with real output.

Run against a running server:

    python demo_phase2.py                        # http://127.0.0.1:8765/mcp
    python demo_phase2.py http://host:port/mcp

Each block shows the arguments and the shape of the answer, which is also the quickest
way to see how the tools are meant to be called.
"""

from __future__ import annotations

import asyncio
import json
import sys

from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"


def show(label: str, payload: dict, keep: int = 420) -> None:
    text = json.dumps(payload, indent=2)
    print(f"\n{'-' * 74}\n{label}\n{'-' * 74}")
    print(text if len(text) <= keep else text[:keep] + "\n  ... (truncated)")


async def main() -> int:
    async with Client(URL) as client:
        tools = await client.list_tools()
        print(f"connected: {len(tools)} tools on {URL}")

        summary = (await client.call_tool("get_module_summary", {"component": "Reports"})).data
        print(f"\n{'=' * 74}\n1. get_module_summary(component='Reports')\n{'=' * 74}")
        print(f"  total={summary['total']}  executable={summary['executable']}  "
              f"automated={summary['automated']}  automation_rate={summary['automation_rate']}")
        print(f"  by_priority  : {summary['by_priority']}")
        print(f"  by_test_type : {summary['by_test_type']}")
        print(f"  top case     : {summary['highest_priority_cases'][0]['Issue Key']} "
              f"{summary['highest_priority_cases'][0]['Summary'][:52]}")

        gaps = (await client.call_tool("find_coverage_gaps", {"min_cases": 60})).data
        print(f"\n{'=' * 74}\n2. find_coverage_gaps(min_cases=60)\n{'=' * 74}")
        print(f"  gap_count={gaps['gap_count']}  checked={gaps['checked_cases']} cases")
        for gap in gaps["gaps"][:4]:
            print(f"    {gap['component']:22} {gap['dimension']:10} {gap['value']:16} cases={gap['cases']}")

        matrix = (await client.call_tool("get_priority_matrix", {})).data
        print(f"\n{'=' * 74}\n3. get_priority_matrix()\n{'=' * 74}")
        header = "  " + f"{'component':24}" + "".join(f"{c:>9}" for c in matrix["columns"]) + f"{'total':>8}"
        print(header)
        for row in matrix["rows"][:5]:
            print("  " + f"{row['component']:24}" + "".join(f"{row[c]:>9}" for c in matrix["columns"]) + f"{row['total']:>8}")
        print("  " + f"{'TOTAL':24}" + "".join(f"{matrix['column_totals'][c]:>9}" for c in matrix["columns"]) + f"{matrix['grand_total']:>8}")

        dupes = (await client.call_tool("find_duplicate_scenarios", {"limit": 3})).data
        print(f"\n{'=' * 74}\n4. find_duplicate_scenarios(limit=3)\n{'=' * 74}")
        print(f"  groups={dupes['duplicate_group_count']}  redundant rows={dupes['redundant_row_count']}")
        for group in dupes["groups"]:
            print(f"    {group['rows']}x  {group['summary'][:56]}")
            print(f"         keys={group['issue_keys']}")
            print(f"         varies_by={group['varies_by']}")

        sample = (await client.call_tool("sample_test_cases", {"size": 5, "seed": 42})).data
        print(f"\n{'=' * 74}\n5. sample_test_cases(size=5, seed=42)\n{'=' * 74}")
        print(f"  population={sample['population']}  returned={sample['returned']}  seed={sample['seed']}")
        print(f"  keys={[row['Issue Key'] for row in sample['results']]}")
        again = (await client.call_tool("sample_test_cases", {"size": 5, "seed": 42})).data
        print(f"  same seed again -> {[row['Issue Key'] for row in again['results']]}  (reproducible)")

        suite = (await client.call_tool(
            "build_test_suite",
            {"target_size": 25, "components": ["Reports"], "priority_mix": {"Highest": 3, "High": 2, "Medium": 1}},
        )).data
        print(f"\n{'=' * 74}\n6. build_test_suite(target_size=25, components=['Reports'], priority_mix=...)\n{'=' * 74}")
        print(f"  selected={suite['selected_count']}/{suite['target_size']}  met_target={suite['met_target']}")
        print(f"  requested={suite['requested_per_priority']}")
        print(f"  achieved ={suite['achieved_per_priority']}")
        print(f"  composition: {json.dumps(suite['composition'])}")
        print(f"  keys={suite['issue_keys']}")

        diff = (await client.call_tool(
            "compare_test_sets",
            {"left": {"components": ["Reports"]}, "right": {"components": ["Funnels"]}},
        )).data
        print(f"\n{'=' * 74}\n7. compare_test_sets(Reports vs Funnels)\n{'=' * 74}")
        print(f"  left={diff['left']['count']}  right={diff['right']['count']}  "
              f"overlap={diff['overlap_count']}  jaccard={diff['jaccard_similarity']}")

        print(f"\n{'=' * 74}\nall 7 phase-2 tools executed successfully\n{'=' * 74}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
