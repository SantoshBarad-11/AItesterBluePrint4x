"""Call any TestCreator MCP tool, over HTTP or stdio, with clean JSON arguments.

Exists because passing structured JSON through a shell is fragile: PowerShell strips the
inner quotes from `--tool-args-json`, so `{"components":["Funnels"]}` arrives mangled. A
file rarely is.

    python call_tool.py get_top_test_cases '{"components":["Funnels"],"limit":5}'
    python call_tool.py build_test_suite '{"target_size":15,"components":["Reports"]}'
    python call_tool.py list_components
    python call_tool.py describe_dataset --url https://host.trycloudflare.com/mcp
    python call_tool.py get_test_case '{"issue_key":"VWO-1001"}' --brief
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from fastmcp import Client

DEFAULT_URL = "http://127.0.0.1:8765/mcp"


async def run(url: str, tool: str, arguments: dict) -> int:
    async with Client(url) as client:
        available = [t.name for t in await client.list_tools()]
        if tool not in available:
            print(f"unknown tool {tool!r}. Available:\n  " + "\n  ".join(available))
            return 2
        result = await client.call_tool(tool, arguments)
        payload = getattr(result, "data", None)
        if payload is None:
            print(result)
            return 0
        return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Call one TestCreator MCP tool")
    parser.add_argument("tool", help="tool name, e.g. get_top_test_cases")
    parser.add_argument("arguments", nargs="?", default="{}", help="JSON object of arguments")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--brief", action="store_true",
                        help="print counts and keys instead of the full payload")
    options = parser.parse_args()

    try:
        arguments = json.loads(options.arguments)
    except json.JSONDecodeError as failure:
        print(f"arguments must be a JSON object: {failure}")
        return 2
    if not isinstance(arguments, dict):
        print("arguments must be a JSON object, e.g. {\"limit\": 5}")
        return 2

    payload = asyncio.run(run(options.url, options.tool, arguments))

    if options.brief and isinstance(payload, dict):
        summary = {key: value for key, value in payload.items() if key != "results"}
        print(json.dumps(summary, indent=2, default=str))
        for row in payload.get("results", []) or payload.get("groups", []):
            label = row.get("Issue Key") or row.get("scenario_key")
            print(f"  {label}  {row.get('Priority', ''):8} {row.get('Status', ''):10} "
                  f"{(row.get('Summary') or '')[:60]}")
    else:
        print(json.dumps(payload, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
