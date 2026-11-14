"""Introspect the live server: every tool, resource, resource template and prompt.

MCP separates these primitives, so this reports exactly which ones the server exposes
rather than assuming tools are the whole story.
"""

from __future__ import annotations

import asyncio
import inspect
import sys

from fastmcp import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765/mcp"


async def main() -> int:
    async with Client(URL) as client:
        tools = await client.list_tools()
        print(f"TOOLS: {len(tools)}")
        for tool in tools:
            first = (tool.description or "").strip().splitlines()[0]
            print(f"\n  {tool.name}")
            print(f"    title: {tool.title}")
            print(f"    what : {first}")
            schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}
            props = schema.get("properties") or {}
            required = set(schema.get("required") or [])
            if not props:
                print("    args : (none)")
            for name, spec in props.items():
                kind = spec.get("type") or spec.get("anyOf") or "any"
                if isinstance(kind, list):
                    kind = "/".join(str(part.get("type", part)) for part in kind)
                marker = "required" if name in required else "optional"
                default = spec.get("default")
                default_text = f" default={default!r}" if default is not None else ""
                print(f"      - {name}: {kind} ({marker}){default_text}")

        for label, fetch in (
            ("RESOURCES", client.list_resources),
            ("RESOURCE TEMPLATES", client.list_resource_templates),
            ("PROMPTS", client.list_prompts),
        ):
            try:
                items = await fetch()
            except Exception as failure:  # noqa: BLE001
                print(f"\n{label}: not supported by this server ({type(failure).__name__})")
                continue
            print(f"\n{label}: {len(items)}")
            for item in items:
                name = getattr(item, "uri", None) or getattr(item, "name", None)
                description = getattr(item, "description", None) or ""
                print(f"  - {name}  {description[:70]}")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
