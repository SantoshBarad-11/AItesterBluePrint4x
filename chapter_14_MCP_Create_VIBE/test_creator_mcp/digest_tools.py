"""Print a readable digest of a tools/list payload captured from a live server."""

from __future__ import annotations

import json
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
raw = path.read_text(encoding="utf-8", errors="replace")
start = raw.find("{")
data = json.loads(raw[start:])
tools = data["tools"]

print(f"{len(tools)} tools exposed over the public endpoint\n")
print(f"  {'tool':28} {'args':>4} {'req':>3}  description")
print("  " + "-" * 88)
for tool in tools:
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    first = (tool.get("description") or "").strip().splitlines()[0]
    print(f"  {tool['name']:28} {len(props):>4} {len(required):>3}  {first[:54]}")

total_args = sum(len((t.get("inputSchema") or {}).get("properties") or {}) for t in tools)
total_required = sum(len((t.get("inputSchema") or {}).get("required") or []) for t in tools)
print(f"\n  totals: {len(tools)} tools, {total_args} arguments, {total_required} required")
