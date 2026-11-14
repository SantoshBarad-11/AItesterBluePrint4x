"""Verify the HTTP endpoint the MCP Inspector will connect to.

Speaks the real MCP protocol over Streamable HTTP against the running server, so a
successful run means the Inspector's URL is correct and functional.
"""

from __future__ import annotations

import asyncio
import sys

from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"


async def main() -> int:
    print(f"connecting to {URL} ...")
    async with Client(URL) as client:
        tools = await client.list_tools()
        print(f"OK  handshake complete over HTTP - {len(tools)} tools\n")
        for tool in tools:
            first_line = (tool.description or "").strip().splitlines()[0]
            print(f"  {tool.name:28} {first_line[:70]}")

        described = (await client.call_tool("describe_dataset", {})).data
        print(f"\ndescribe_dataset  rows={described['rows']}  data_version={described['data_version']}")

        top = (await client.call_tool("get_top_test_cases", {"components": ["Reports"], "limit": 2})).data
        print(f"\nget_top_test_cases(Reports, 2)  matched={top['matched']}  returned={top['returned']}")
        for row in top["results"]:
            print(f"  {row['Issue Key']}  {row['Priority']:8} {row['Summary'][:62]}")

    print("\nHTTP transport verified")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
