"""Verify the server over stdio, exactly as an MCP client launches it.

This spawns the server as a subprocess using the command/args you would put in a client
config, so it proves the connection string rather than just the in-process API.
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import sys

from fastmcp import Client

PROJECT = pathlib.Path(__file__).resolve().parent
PYTHON = PROJECT / ".venv" / "Scripts" / "python.exe"
SERVER = PROJECT / "server.py"


async def main() -> int:
    command = {"command": str(PYTHON), "args": [str(SERVER)]}
    if not PYTHON.is_file():
        print(f"FAIL: interpreter not found at {PYTHON}")
        return 1

    # Same shape a client config uses, which is why this verifies the connection string.
    config = {
        "mcpServers": {
            "testcreator": {"command": str(PYTHON), "args": [str(SERVER)]},
        }
    }

    async with Client(config) as client:
        tools = await client.list_tools()
        print(f"connected over stdio, {len(tools)} tools:")
        for tool in tools:
            first_line = (tool.description or "").strip().splitlines()[0]
            print(f"  - {tool.name}: {first_line[:78]}")

        described = (await client.call_tool("describe_dataset", {})).data
        print(
            f"\ndescribe_dataset -> rows={described['rows']} "
            f"scenarios={described['distinct_scenarios']} data_version={described['data_version']}"
        )

        top = (await client.call_tool("get_top_test_cases", {"components": ["Funnels"], "limit": 3})).data
        print(f"\nget_top_test_cases(Funnels, 3) -> matched={top['matched']} returned={top['returned']}")
        for row in top["results"]:
            print(f"  {row['Issue Key']}  {row['Priority']:8} {row['Status']:10} {row['Summary'][:60]}")

        bad = await client.call_tool("search_test_cases", {"components": ["Nope"]}, raise_on_error=False)
        print(f"\nunknown component -> is_error={bad.is_error}")
        print(f"  message: {json.dumps(bad.content[0].text)[:180] if bad.content else ''}")

    print("\nOK: stdio transport verified end to end")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
