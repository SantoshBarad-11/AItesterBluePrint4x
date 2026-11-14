# 🧠 LLM.md — Schemas, Rules & Architecture Thinking

> This is the **reasoning layer's** design document. It holds the JSON contracts, the behavioral rules that keep the LLM deterministic, and the architectural invariants from B.L.A.S.T.
> Status: DRAFT — needs user sign-off before Phase 3 coding.

---

## 1. Core Principle

**LLMs are probabilistic; business logic must be deterministic.**
- The LLM must **never invent facts** about the ticket (no memory-based acceptance criteria).
- The LLM may only **transform** data that the fetch layer already retrieved from Jira.
- Anything that can be a rule, an if/else, or a schema must NOT be left to the LLM.

---

## 2. Data Schemas (Input / Output Contracts)

### 2.1 Input Schema — what the user gives

```json
{
  "jira_id": "PROJ-123",
  "options": {
    "depth": "standard",            // "quick" | "standard" | "deep"
    "include_negative": true,       // add negative + edge case suites
    "include_automation_hints": true,
    "output_format": "markdown",    // "markdown" | "gherkin" | "json"
    "deliver_to_jira": false        // post plan back as a Jira comment
  }
}
```

### 2.2 Normalized Issue Schema (fetch layer → planning layer)

```json
{
  "schema_version": "1.0",
  "fetched_at": "2026-09-02T10:00:00Z",
  "key": "PROJ-123",
  "id": "10001",
  "url": "https://site.atlassian.net/browse/PROJ-123",
  "summary": "…",
  "type": "Story | Bug | Task | Epic",
  "status": "…",
  "priority": "…",
  "labels": [],
  "components": [],
  "description_plain": "…",            // stripped from ADF/HTML → deterministic
  "acceptance_criteria": ["…"],        // from custom field OR parsed from description; source flagged
  "acceptance_source": "custom_field|custom_field_<id>|description|none",
  "parent_epic": null,
  "subtasks": [{"key": "", "summary": "", "status": ""}],
  "linked_issues": [{"key": "", "relation": "blocks|relates|duplicates|…"}],
  "comments": [{"author": "", "body": "", "created": ""}],
  "attachments": [{"filename": "", "url": ""}]
}
```

### 2.3 Output Schema — the Test Plan (the deliverable)

```json
{
  "plan_id": "TP-PROJ-123",
  "source_issue": {"key": "PROJ-123", "url": "…"},
  "generated_at": "…",
  "generator": "blast-test-plan-agent v0.1",
  "objective": "Verify that <summary> meets acceptance criteria",
  "scope": {
    "in_scope": ["web app UI", "API endpoints"],
    "out_of_scope": ["performance", "security"]
  },
  "test_suites": [
    {
      "id": "S1",
      "name": "Functional — Acceptance Criteria",
      "strategy": "Each acceptance criterion maps to ≥1 test case (traceability).",
      "cases": [
        {
          "id": "TC-S1-001",
          "title": "…",
          "preconditions": [],
          "steps": [],
          "expected": [],
          "priority": "high|medium|low",
          "linked_ac": "AC1",           // ← traceability to acceptance criteria
          "type": "positive|negative|edge|regression",
          "automation_hint": "playwright|api|unit|manual"
        }
      ]
    }
  ],
  "risks": [],
  "entry_criteria": [],
  "exit_criteria": [],
  "open_questions": []                  // things the LLM could NOT derive → asks the human
}
```

> **Rule:** `type`, `priority`, `automation_hint` are constrained enums, not free text.

---

## 3. Behavioral Rules (the "Do Not" list)

1. **Do NOT invent acceptance criteria** — pull from the real source (custom field → description → else leave empty and flag).
2. **Do NOT answer from memory** — if the ticket has no description/AC and no linked docs, produce an `open_questions` list instead of guessing.
3. **Do NOT hard-code custom field IDs** — always resolve the AC field at runtime via `/rest/api/3/field`.
4. **Do NOT conflate API versions** — `api/3` (Cloud) vs `api/2` (Server) must be detected, never assumed.
5. **DO keep traceability** — every test case must reference its source (AC line, description paragraph, linked issue).
6. **DO use constrained enums** for priority/type/automation hints (schema validation catches drift).
7. **DO flag inferred content** — mark anything derived by heuristic (not verbatim from Jira) with `"inferred": true`.
8. **DO plan negative + edge cases** only when `options.include_negative` is true (don't bloat by default).
9. **DO fail loudly with context** — errors report the HTTP status and the field that failed, e.g. `AC field customfield_10026 not found on this issue`.
10. **Never expose secrets in logs or output** — redact tokens in any error dump.

---

## 4. Architecture Invariants (B.L.A.S.T. 3-Layer)

### Layer 1 — Architecture (`architecture/`) — Markdown SOPs
- One SOP per concern: `sop_fetch_jira.md`, `sop_normalize_issue.md`, `sop_generate_plan.md`, `sop_deliver.md`.
- **Golden Rule:** SOP changes BEFORE code changes. Code must always match the SOP.

### Layer 2 — Navigation (Decision Making / Orchestration)
- A thin router decides order: `fetch → normalize → detect AC → plan → style → deliver`.
- The router holds NO business logic; it calls Layer-3 tools and the LLM prompt in the right sequence.
- The LLM is invoked ONLY inside `generate_plan` (synthesis of test ideas from already-fetched facts).

### Layer 3 — Tools (`tools/`) — Deterministic Python
- `fetch_jira.py` — requests + retry/backoff; writes raw JSON to `.tmp/`
- `normalize_issue.py` — maps raw Jira JSON → Normalized Issue Schema (AC detection heuristic here)
- `validate_plan.py` — asserts output JSON matches schema (jsonschema)
- All secrets from `.env`; intermediate files in `.tmp/`; no state in code.

```
Flow:
  [User: PROJ-123]
        │
        ▼
  tools/fetch_jira.py ──► .tmp/raw_PROJ-123.json
        │
        ▼
  tools/normalize_issue.py ──► .tmp/normalized_PROJ-123.json
        │
        ▼
  Layer 2 Router ──► (LLM synthesis prompt, facts injected)
        │
        ▼
  tools/validate_plan.py ──► plan JSON ──► Stylize (MD/Gherkin) ──► deliver
```

---

## 5. Prompt Design Notes (for the synthesis step)

- The LLM prompt should be structured as **template + injected JSON facts**, never freeform conversation.
- Include the frozen Normalized Issue JSON inline; instruct: "Use ONLY the JSON below. Do not add external knowledge."
- Output must be **valid JSON matching schema v1.0** — feed the schema into the prompt and validate after.
- Temperature ~0.2 (low) for reliability; retry once on schema-validation failure before surfacing an error.

---

## 6. Open Questions for the User (feeds back into schema)

1. Jira Cloud or Server? (changes base URL + API version everywhere)
2. Where does Acceptance Criteria live in YOUR projects? (custom field name/ID, or inside description?)
3. What fields do you care about? (labels, components, sprint, epic, linked bugs?)
4. Output: Markdown file only, or also machine-readable JSON / Gherkin for automation?
5. Depth default: quick smoke vs full functional + negative? Should test cases be Playwright-ready?

> Schema is DRAFT until Q1–Q5 are answered → then freeze schema_version 1.0 in this file.
