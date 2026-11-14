# 01 — TestCreator MCP (TC MCP) — Build Plan

**Status:** **Phases 1 and 2 implemented** — see [test_creator_mcp/](./test_creator_mcp/) · **Data:** [data/vwo_5000_test_cases.csv](./data/vwo_5000_test_cases.csv) · **Objective:** [00_Objective.md](./00_Objective.md)

> **18 read-only tools** live over stdio and HTTP: the full Phase 1 retrieval set plus all Phase 2
> analysis tools (`get_module_summary`, `find_coverage_gaps`, `get_priority_matrix`,
> `find_duplicate_scenarios`, `sample_test_cases`, `build_test_suite`, `compare_test_sets`).
> Remaining scope is Phase 3 (auth, Docker, authoring) — and Tier 4 write tools stay unbuilt by
> design, since read-only is locked (§3 decision 4).

---

## 1. Why this exists

Give QA engineers and developers a shared, tool-based interface to the 5,000-case VWO regression
suite, so a person (or an agent) can ask *"what must I run for Reports?"* and get a defensible,
priority-ranked answer — instead of scrolling a spreadsheet.

Sharing matters as much as the data: the server is meant to be handed to other QA/dev, so
**transport, packaging and safety** are first-class concerns, not afterthoughts.

---

## 2. What the data actually is

Measured from the file, not assumed.

| Property | Value |
|---|---|
| Rows / columns / size | 5,000 / 14 / 3.66 MB |
| Columns | `Issue Type, Issue Key, Summary, Description, Priority, Component, Labels, Test Type, Preconditions, Steps, Expected Result, Browser, Device, Status` |
| Empty cells | **0** — no null handling needed anywhere |
| Identifier | `Issue Key` = `VWO-1001` … `VWO-6000`, **contiguous, 5,000 unique** |
| `Component` | 17 values, ~270–333 rows each (well balanced) |
| `Priority` | 4 values: **Highest 396**, High 1,546, Medium 2,198, Low 860 |
| `Test Type` | 9 values: Functional 1,516 · Negative 810 · UI/UX 515 · API 415 · Boundary 406 · Regression 379 · Security 368 · Accessibility 321 · Performance 270 |
| `Status` | Ready 2,234 · Automated 1,594 · Draft 757 · Deprecated 415 |
| `Browser` / `Device` | 4 each: Safari 19, Firefox 141, Chrome 148, Edge 148 / desktop, mobile (Android), mobile (iOS), tablet |
| `Steps` | always `1. … | 2. … | 3. … | 4. …` — 100% numbered, ` | ` separated |
| `Summary` | always `[Component] <Test Type>: <action>` — the bracket module equals the `Component` column in **all 5,000 rows** |
| Row text size | Summary ~39–85 · Description ~142–197 · Preconditions ~86–113 · Steps ~197–263 · Expected ~66–102 chars |

### Quirks that will bite us if we ignore them

1. **`Priority` is not JQL-shaped.** It is `Highest/High/Medium/Low` — there is no `Critical`, and
   `Highest` is unusual. Alphabetical sorting gives the *wrong* order (`High` < `Highest` < `Low` <
   `Medium`). Sorting must use an explicit rank map.
2. **415 rows are `Deprecated`.** Any "give me tests for module X" tool that ignores `Status` will
   hand people dead tests. Excluding Deprecated must be the **default**, and it must be visible.
3. **5,000 rows but only 1,520 distinct summaries** — rows are *variations*, not copies. A repeated
   summary typically differs by `Browser`, `Device`, `Priority` and `Status` (9 of 12 rows in the
   heaviest example also differ in `Steps`). So "top 10 for Funnels" must say whether it dedupes by
   scenario, or it will return the same scenario four times over four devices.
4. **439 scenarios are genuinely repeated** — identical `(Summary, Steps, Expected Result)`. 4,534
   distinct scenarios, of which 4,095 appear once. This is *the* thing a dedupe/overlap tool should
   surface.
5. **`Labels` are derivable and slightly misleading.** They are `<component-slug> <type-slug>
   regression`. The token `regression` appears **5,379** times for 5,000 rows — because
   Regression-type tests carry it twice (`5,000 + 379 = 5,379`). A naive label count double-counts.
6. **`[Component]` in `Summary` duplicates the `Component` column** (verified equal for all rows) —
   index on the column only, and don't let a tool filter on both.
7. **`Test Type` exists twice** (as a column, and inside `Summary`/`Labels`) — normalise to the
   column, and keep them consistent when authoring new rows.

---

## 3. Design decisions to lock before coding

1. **The CSV is the source of truth.** Load and validate at startup; fail fast on schema or enum
   drift. Do not silently coerce. A regenerated CSV with a new `Priority` value should stop the
   server, not produce surprising results.
2. **`Issue Key` is the only identity.** Every tool that returns cases returns the key; every
   write/handoff accepts keys. Never rely on row order.
3. **Fewer, richer tools beat many narrow ones.** One parameterised `search_test_cases` plus a
   handful of purpose-named conveniences routes more reliably than 25 near-identical
   `get_by_<field>` tools — with MCP the model picks tools by name and description, and a flat list
   of lookalikes causes misrouting. We still expose the objective's "by priority / by module /
   with limits" as *first-class intent*, just not as 15 separate entry points.
4. **Read-only in v1 — locked.** The server never mutates the CSV; the file stays human-edited. The
   write tools in §5 Tier 4 are *designed but deliberately not built*, so there is no write path to
   misconfigure. If they are ever added they must sit behind `--allow-write`, be dry-run by default,
   and write atomically via temp file + replace, after taking a backup.
5. **Compact by default, detail on request.** A `detail` parameter (`brief` | `standard` | `full`).
   `brief` = key, summary, priority, component, test type, status. `full` adds description,
   preconditions, steps (as an array), expected result, browser, device, labels.
6. **Hard limits that protect the context window.** `limit` defaults to 10, caps at 50. No tool can
   ever return all 5,000 rows; bulk work goes through export tools that write to a file.
7. **Deterministic ordering.** Sort by priority rank, then `Issue Key`. Documented, stable between
   calls, so two runs agree and diffs are meaningful.
8. **Every response carries `data_version`** — row count + SHA-256 of the CSV. Answers become
   reproducible and you can tell when a stale agent is quoting an old suite.
9. **No network calls, no secrets.** The server only reads the local CSV and returns JSON. Nothing
   in this dataset is sensitive, and nothing should ever be phoning home.

---

## 4. Architecture

```
FastMCP server (testcreator-mcp)
├── loader      CSV → validated records; asserts schema, enums, key uniqueness
├── index       in-memory indexes: by key, by component, by priority, by status, by (type, device)
│               + precomputed scenario groups for dedupe/overlap
├── query       filter/sort/paginate/project engine (one place where the rules live)
├── tools       thin MCP wrappers: validate args → call query → shape response
└── transport   stdio (local IDE) | http (team share) + auth token
```

**Why in-memory, not a database.** 5,000 rows × ~650 chars ≈ 3 MB of text — trivial. A database
adds a moving part with no benefit at this size, and the CSV stays the single artefact QA already
owns. If the suite grows past ~100k rows, add an optional SQLite build step behind the same query
layer; the tool surface does not change.

**Hot reload.** Watch the CSV `mtime`; rebuild the index on change and bump `data_version`. Lets
QA refresh the file without restarting a shared server.

**Packaging.** `pyproject.toml` with FastMCP, a console entry point
(`testcreator-mcp`), pinned deps, `uv` for local dev. A small Dockerfile follows in Phase 3 for
parity when sharing.

---

## 5. Tool catalogue

**Shared argument conventions** (defined once, reused everywhere):

| Argument | Type | Notes |
|---|---|---|
| `components` | `list[str]` | 17 valid values; case-insensitive; unknown value → error listing valid ones |
| `priorities` | `list[str]` | `Highest \| High \| Medium \| Low`; ordered by rank, never alphabetically |
| `test_types` | `list[str]` | the 9 values |
| `statuses` | `list[str]` | default `["Ready", "Automated"]`; `Deprecated` must be asked for explicitly |
| `browsers`, `devices` | `list[str]` | 4 each |
| `text` | `str` | substring/term match over Summary, Description, Steps |
| `limit` / `offset` | `int` | default 10 · cap 50 · `offset` for paging |
| `detail` | `str` | `brief` (default) · `standard` · `full` |

### Tier 0 — orientation (cheap, always safe to call)

| # | Tool | Purpose | Returns |
|---|---|---|---|
| 1 | `describe_dataset` | "What is in here?" | rows, columns, `data_version`, source path, file mtime |
| 2 | `get_field_reference` | Column contract so callers (human or agent) write valid data | per column: type, allowed values, format rule, example |
| 3 | `list_components` | The 17 modules with counts by priority and status | one row per module |
| 4 | `list_enum_values` | All enum domains + counts + priority **rank order** | priorities, statuses, test types, browsers, devices |
| 5 | `get_coverage_overview` | Readiness at a glance | per module: total, Ready/Automated/Draft/Deprecated |

### Tier 1 — core retrieval (the objective's ask)

| # | Tool | Purpose | Key params |
|---|---|---|---|
| 6 | `search_test_cases` | **The workhorse.** Any combination of filters, one implementation | all conventions above |
| 7 | `get_test_case` | Exact lookup of one case | `issue_key`, `detail="full"` |
| 8 | `get_test_cases` | Batch fetch for handoff/export | `issue_keys[]`, `detail` |
| 9 | `get_top_test_cases` | **Headline tool.** Ranked, scenario-deduped cases for a module — "what do I run first?" | `components`, `limit`, `dedupe_scenarios=True`, `include_browsers[]` |
| 10 | `get_test_cases_by_priority` | Intent-named convenience over `search_test_cases` | `priority` **or** `min_priority`, `limit` |
| 11 | `get_next_test_cases` | Paging for suite building without re-sending everything | `after_issue_key`, filters, `limit` |

### Tier 2 — planning & analysis (where the real value is)

| # | Tool | Purpose |
|---|---|---|
| 12 | `get_module_summary` | Per module: counts by priority, type, status, device |
| 13 | `find_coverage_gaps` | Missing `(module × test type)` and `(module × device)` combinations — e.g. modules with no Security or Performance coverage |
| 14 | `get_priority_matrix` | Module × priority cross-tab |
| 15 | `find_duplicate_scenarios` | The 439 repeated scenarios, grouped, with their keys — dedupe and consolidation candidates |
| 16 | `sample_test_cases` | Seeded random sample within filters, for exploratory/spot checks (reproducible via `seed`) |
| 17 | `build_test_suite` | Compose a suite to a target: size + priority mix + type mix + device/browser constraints → planned keys, rationale, and achieved-vs-requested coverage |
| 18 | `compare_test_sets` | Two filters or two key lists → only-in-A, only-in-B, overlap (release-to-release diff) |

### Tier 3 — authoring (the "TestCreator" half)

| # | Tool | Purpose |
|---|---|---|
| 19 | `validate_test_case` | Check a candidate row against the real schema and conventions (enum values, `[Component] Type: action` summary, numbered ` | `-separated steps, non-empty fields) → errors + warnings |
| 20 | `draft_test_case` | Deterministic skeleton for a given module/type/priority/feature, using the next free `Issue Key` and the file's own phrasing patterns — no LLM call, so it is reviewable and repeatable |
| 21 | `draft_test_matrix` | Expand one seed case across a browser/device matrix into N valid drafts |

### Tier 4 — write tools — **NOT in v1** (designed only, see decision 4)

> Read-only is locked for v1: the CSV stays human-edited. These are recorded so the surface is
> understood, not because they will be built. A `build_test_suite` result is handed back as keys
> for a human to action, never written into the file.

| # | Tool | Guard rails |
|---|---|---|
| 22 | `append_test_cases` | dry-run default · validates first · backup · atomic replace · returns the diff |
| 23 | `update_test_cases` | allow-listed fields only (e.g. `Status`, `Priority`) · keys required · dry-run default |
| 24 | `mark_deprecated` / `restore_test_case` | narrow, high-consequence intents get their own tool so they read clearly |

### Tier 5 — export

| # | Tool | Purpose |
|---|---|---|
| 25 | `export_test_cases` | Write a filtered/selected set to `csv` \| `json` \| `md` at a path; return the path + count + `data_version` |
| 26 | `export_jira_import_csv` | The source is already Jira-shaped; emit an import-ready file |

**Minimum useful set (Phase 1) = tools 1–9.** Everything after that is additive.

---

## 6. Phases

| Phase | Scope | Exit criteria |
|---|---|---|
| **1 — Read-only MVP** | Tools 1–9. Loader + validation, in-memory index, `search`, `get`, `top`, orientation tools. stdio transport. | **Done.** 11 tools live, 12 tests passing, stdio verified end to end |
| **2 — Planning** | Tools 10–18. Dedupe, gaps, matrix, suite builder, compare, sampling. | **Done.** 7 analysis tools live (18 total), 19 tests passing; `find_coverage_gaps` surfaces 144 thin combinations at `min_cases=60`, `find_duplicate_scenarios` finds all 439 groups |
| **3 — Share & author** | HTTP transport + auth, Docker, hot reload, tools 19–21 (authoring). | A second machine/colleague connects and gets identical answers |
| **4 — Writes (deferred)** | Tools 22–24. **Not planned** — read-only is locked for v1. | Revisit only if human-edited CSV becomes a bottleneck |

---

## 7. Non-goals

- Not a test **execution** engine — no Selenium/Playwright runners.
- Not a Jira client — no sync, no JQL, no ticket creation (the CSV is the boundary).
- Not an LLM pipeline — `draft_test_case` is templated and deterministic by design, so its output
  can be reviewed and diffed.
- Not test **data** generation (payloads, credentials, fixtures).
- Not a reporting product — exports are files, not dashboards.

---

## 8. Risks and mitigations

| Risk | Why it matters | Mitigation |
|---|---|---|
| Enum drift in a regenerated CSV | A new `Priority`/`Status` value silently changes results | Validate enums at load; fail fast; report the delta |
| Deprecated tests leaking in | Human runs a dead test | Default excludes Deprecated; response always states the status filter applied |
| Duplicate scenarios inflating "top N" | Same test appears 4× (one per device) and looks like coverage | `dedupe_scenarios` default on in `get_top_test_cases`; duplicates tool for cleanup |
| Priority sorting by string | Wrong order, plausible-looking output | Explicit rank map in one place, asserted by a unit test |
| Big payloads blowing context | Agent gets 50 full cases with steps | `detail` levels + 50-row cap + exports for bulk |
| Stale answers | Someone quotes last quarter's suite | `data_version` in every response |
| Write races / corruption | CSV is a shared artefact | Writes off by default, atomic replace, backup, single writer |
| Tool sprawl | Model picks the wrong tool; users confused | One `search_test_cases`; new tools must have distinct *intent*, not a new filter |

---

## 9. Acceptance criteria & test plan

Tested with FastMCP's in-memory client, no network.

- **Data assertions:** 5,000 rows · 17 components · 4 priorities · 9 test types · 4 statuses ·
  5,000 unique keys · 0 empty cells · 4,534 distinct scenarios · 439 repeated groups ·
  non-deprecated count **4,585**.
- **Sorting:** `priorities=["Highest","High"]` returns Highest before High; asserting against
  alphabetical order fails loudly.
- **Default status filter:** `get_top_test_cases(components=["Funnels"])` contains no Deprecated row.
- **Determinism:** same call twice → identical ordering and `data_version`.
- **Limits:** `limit=1000` clamps to 50 and says so; `limit=0`/negative rejected.
- **Unknown enum:** `components=["Nope"]` errors and lists valid values (no silent empty result —
  that failure mode wastes the most time).
- **Golden queries:** the four questions in the objective, answered and asserted.
- **No write path:** the registered tool list contains no mutating tool — `append`, `update` and
  `mark_deprecated` are absent by construction, not merely disabled by a flag.

---

## 10. Open questions

1. ~~Read-only or writes?~~ **Resolved — read-only for v1; the CSV stays human-edited.** Tier 4 is
   designed but out of scope, so nothing can mutate the suite.
2. **Transport:** stdio for each person's IDE, or one shared HTTP endpoint for the team? Sharing
   implies auth, a host, and an owner.
3. **Is the CSV generated?** If it is exported from Jira/test-management, a future tool should
   refresh from that source rather than a human copying files — and `Issue Key` handling becomes
   a sync question.
4. **`Highest` semantics:** is `Highest` a real severity tier (run before `High`), or a data-entry
   artefact from generation? It changes the ranking story.
5. **Dedupe default:** is collapsing repeats by scenario the *right* default for "top test cases",
   or do we surface per-device rows and let the caller collapse?
