# TestCreator MCP

Read-only MCP tools over the VWO regression suite — 5,000 test cases across 17 modules.
Ask *"what should I run for Funnels?"* and get a priority-ranked, scenario-deduplicated
answer with the exact Issue Keys.

Built with [FastMCP](https://gofastmcp.com). **The server never writes to the data.**
There is no mutating tool.

---

## Quick start

The `.venv` is already created and FastMCP installed. To rebuild from scratch:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Verify everything works — 12 tests over the real MCP protocol, then a live stdio handshake:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe verify_connection.py
```

---

## Connecting a client

Absolute paths, so the config works regardless of the client's working directory.

| Item | Value |
|---|---|
| Interpreter | `C:\AITesterBlueprint4x\chapter_14_MCP_Create_VIBE\test_creator_mcp\.venv\Scripts\python.exe` |
| Server | `C:\AITesterBlueprint4x\chapter_14_MCP_Create_VIBE\test_creator_mcp\server.py` |
| Transport | `stdio` |

### VS Code / GitHub Copilot

Already wired up in [`.vscode/mcp.json`](../../.vscode/mcp.json) at the repo root:

```json
{
  "servers": {
    "testcreator": {
      "type": "stdio",
      "command": "C:\\AITesterBlueprint4x\\chapter_14_MCP_Create_VIBE\\test_creator_mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\AITesterBlueprint4x\\chapter_14_MCP_Create_VIBE\\test_creator_mcp\\server.py"]
    }
  }
}
```

Reload the window, then open the MCP view and start `testcreator`.

### Claude Desktop, Cursor, and other clients

Same server, different wrapper key:

```json
{
  "mcpServers": {
    "testcreator": {
      "command": "C:\\AITesterBlueprint4x\\chapter_14_MCP_Create_VIBE\\test_creator_mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\AITesterBlueprint4x\\chapter_14_MCP_Create_VIBE\\test_creator_mcp\\server.py"]
    }
  }
}
```

### Sharing over HTTP

For colleagues who should not need the repo on their machine, run it once and share the URL:

```powershell
.\.venv\Scripts\python.exe server.py --transport http --host 0.0.0.0 --port 8765
```

Clients then point at `http://<your-host>:8765/mcp`. This has **no authentication** — it is
fine on a trusted LAN, not on the open internet. Add auth before exposing it.

### Sharing publicly for a demo or class

A Cloudflare quick tunnel gives a temporary public HTTPS URL with no account:

```powershell
# terminal 1 — the server, bound to loopback only
.\.venv\Scripts\python.exe server.py --transport http --host 127.0.0.1 --port 8765

# terminal 2 — the tunnel; prints a https://<random>.trycloudflare.com URL
cloudflared tunnel --url http://127.0.0.1:8765
```

Students connect with the printed URL plus `/mcp`, using transport **streamable-http**.
Two minutes to set up, and it needs no inbound firewall rule because the tunnel dials out.

What to know before doing this:

- **The URL is public and unauthenticated.** Anyone who has it can query the whole suite and
  enumerate every test case. That is fine for this dataset, which is synthetic; it would not
  be fine for real customer data. There is no write path, so nothing can be altered.
- **The URL is random and changes on every restart**, and quick tunnels have no uptime
  guarantee. Re-share the new URL each time.
- **The tunnel dies with the terminal** that started it. For a longer session, run it where
  it will stay up — or use a named tunnel with a Cloudflare account.
- **Only the file name is exposed**, not its path. `version_block()` returns `source` as the
  basename, so a shared server never hands out the host's filesystem layout. Set
  `TC_SHOW_SOURCE_PATH=1` to include the full path when debugging locally.
- **No Host-header allowlisting is configured.** FastMCP defaults `http_allowed_hosts` to
  unset, which accepts any Host — which is what makes a tunnel work without extra setup. If
  you ever need to restrict it, pass `allowed_hosts=` to `mcp.run()`.

Example student check without the Inspector UI:

```powershell
npx @modelcontextprotocol/inspector --cli https://<your-url>.trycloudflare.com/mcp --method tools/list
```

### Calling a tool from a shell

Structured arguments need care on PowerShell, which strips the inner quotes from a native
command's arguments. This fails, because the server receives `{components:[Funnels]}`:

```powershell
# WRONG on Windows PowerShell 5.1 - inner quotes are eaten before the process sees them
python call_tool.py get_top_test_cases '{"components":["Funnels"]}'
```

Escape the inner quotes with backslashes:

```powershell
python call_tool.py get_top_test_cases '{\"components\":[\"Funnels\"],\"limit\":5}' --url https://<your-url>.trycloudflare.com/mcp
```

The MCP Inspector CLI has the same issue; it offers `--tool-args-json`, which also needs the
escaping:

```powershell
npx @modelcontextprotocol/inspector --cli https://<your-url>.trycloudflare.com/mcp `
  --method tools/call --tool-name get_top_test_cases `
  --tool-args-json '{\"components\":[\"Funnels\"],\"limit\":5}'
```

`--tool-arg key=value` is simpler but passes **strings only**, so it cannot express the list
arguments (`components`, `priorities`, …) — the server correctly rejects
`components=Funnels` with `Input should be a valid list`.

`call_tool.py` wraps all of this and is the easiest route:

```powershell
python call_tool.py get_top_test_cases '{\"components\":[\"Funnels\"],\"limit\":5}' --brief
python call_tool.py build_test_suite '{\"target_size\":15,\"components\":[\"Reports\"]}'
python call_tool.py find_coverage_gaps '{\"min_cases\":60}' --brief
python call_tool.py list_components
```

Pass `--url` to point at a remote server; without it, localhost is assumed.

---

## The data

`../data/vwo_5000_test_cases.csv`, or whatever `TC_CSV_PATH` points at.

| Property | Value |
|---|---|
| Rows | 5,000 (`VWO-1001` … `VWO-6000`, contiguous and unique) |
| Distinct scenarios | 4,534 — 439 scenarios repeat across browser/device |
| Modules | 17 |
| Priorities | `Highest` 396 · `High` 1,546 · `Medium` 2,198 · `Low` 860 |
| Statuses | `Ready` 2,234 · `Automated` 1,594 · `Draft` 757 · `Deprecated` 415 |

The file is re-read automatically when it changes, so QA can refresh the suite without
restarting the server. Every response carries `data_version` (row count + content hash) —
quote it when reporting, so an answer can be tied to a specific revision.

### Two behaviours worth knowing

- **`Priority` is ranked, not alphabetical.** `Highest > High > Medium > Low`. Sorting it as
  text gives `High < Highest < Low < Medium`, which is wrong; the rank map in
  [tcdata.py](./tcdata.py) is the only place ordering is defined.
- **`Deprecated` rows are excluded by default.** Ask for them explicitly with
  `statuses: ["Deprecated"]`. Every response states the status filter it applied.

An unknown filter value **fails with the list of valid values** rather than returning an
empty list — a silent empty result is the most expensive failure mode for a caller.

At startup the CSV is validated; a missing column, an empty cell, a duplicate `Issue Key`,
or an unknown `Priority`/`Status` stops the server with an explanatory error. A new
`Component`, `Browser` or `Device` is reported as a warning instead, since those are
additive dimensions and should not block a refresh.

---

## Tools (18, all read-only)

### Orientation — no arguments, always safe to call

| Tool | Purpose |
|---|---|
| `describe_dataset` | Row count, columns, `data_version`, warnings |
| `get_field_reference` | Per-column contract: type, allowed values, format |
| `list_components` | The 17 modules, with executability counts |
| `list_enum_values` | Every filterable domain, values + counts, priority in rank order |
| `get_coverage_overview` | Readiness per module, split by status and priority |

### Retrieval

| Tool | Purpose |
|---|---|
| `search_test_cases` | **The workhorse** — any combination of filters |
| `get_test_case` | One case by Issue Key, full detail |
| `get_test_cases` | Batch fetch by keys, for handoff |
| `get_top_test_cases` | **"What do I run first?"** — ranked, deduplicated by scenario |
| `get_test_cases_by_priority` | An exact priority, or that priority and above |
| `get_next_test_cases` | Cursor paging without tracking offsets |

### Planning & analysis (Phase 2)

| Tool | Purpose |
|---|---|
| `get_module_summary` | One module in depth: composition, automation rate, urgent cases |
| `find_coverage_gaps` | Missing or thin module × test-type/device/browser combinations |
| `get_priority_matrix` | Cross-tab of modules against priority/status/type/device/browser |
| `find_duplicate_scenarios` | The scenarios stored more than once, grouped for consolidation |
| `sample_test_cases` | Reproducible seeded sample, optionally stratified |
| `build_test_suite` | Compose a suite to a target size with a requested priority mix |
| `compare_test_sets` | Diff two filter sets: only-in-left, only-in-right, overlap |

Filters: `components`, `priorities`, `min_priority`, `statuses`, `test_types`, `browsers`,
`devices`, `text`. Output control: `limit` (default 10, **cap 50**), `offset`, `sort`, and
`detail` = `brief` | `standard` | `full`. At `full`, `Steps` is returned as a list.

### Worked examples

```
get_top_test_cases(components=["Funnels"], limit=3, detail="standard")
  -> matched=240 (down from 278 rows; repeats collapsed), Highest first:
     VWO-1432  Highest  Ready      [Funnels] Accessibility: check ARIA labels…
     VWO-1628  Highest  Ready      [Funnels] Regression: re-verify funnel builder
     VWO-2084  Highest  Automated  [Funnels] Functional: verify step drop-off

find_coverage_gaps(min_cases=60)
  -> 144 thin combinations, e.g. A/B Testing x mobile (Android) has 59 cases

build_test_suite(target_size=25, components=["Reports"],
                 priority_mix={"Highest": 3, "High": 2, "Medium": 1})
  -> 25/25 selected; requested {'Highest': 13, 'High': 8, 'Medium': 4} == achieved
     25 Issue Keys and the resulting composition by type, status and device

compare_test_sets({"components": ["Reports"]}, {"components": ["Funnels"]})
  -> left=306  right=258  overlap=0  jaccard=0.0   (disjoint modules)
```

Run `python demo_phase2.py` to execute all seven analysis tools against a live server and
print their real output.

---

## Layout

```
server.py             FastMCP app: the 11 tools, hot reload, CLI (stdio | http)
tcdata.py             load + validate + index the CSV; priority rank; scenario identity
tcquery.py            one filter/sort/page/project engine every tool funnels through
verify_connection.py  spawns the server over stdio and exercises it, as a client would
tests/test_tools.py   12 tests asserting against measured facts about the data
```

Design and roadmap: [`01_TestCreatorMCP.plan.md`](../01_TestCreatorMCP.plan.md). Phases 2–4
(coverage gaps, suite builder, duplicate analysis, authoring) are planned but not built.

## Note

FastMCP performs an update check against `pypi.org` on startup. Harmless, but if this runs
somewhere without egress it will log a failed request; pass `show_banner=False` or set the
usual telemetry-disable env vars if that matters.
