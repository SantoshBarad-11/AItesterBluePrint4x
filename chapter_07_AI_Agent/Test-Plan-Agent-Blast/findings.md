# 🔍 Findings — Research, Discoveries & Constraints

**Date:** 2026-09-02
**Author:** System Pilot (AI agent)

---

## 1. Objective

Build a **Test Plan Creator driven by a Jira Issue ID**. Given `PROJ-123`, fetch the ticket (description, acceptance criteria, attachments, comments, linked issues, subtasks) and synthesize a structured test plan.

This file records: what the Jira API offers, how we authenticate, exactly which requests we can make, and constraints discovered.

---

## 2. Jira REST API — Key Discoveries

### 2.1 Two Flavors of Jira

| Flavor | API base path | Auth | Notes |
|---|---|---|---|
| **Jira Cloud** | `/rest/api/3/` | Bearer token (API token) or OAuth 2.0 | Modern, `api/3` |
| **Jira Server / Data Center** | `/rest/api/2/` | Basic auth (username + password or PAT) | Legacy on-prem, `api/2` |

> ⚠️ **Constraint:** Which instance are we targeting? This changes EVERY endpoint below. Need to ask the user (Discovery Q2). Default assumption for now = **Jira Cloud + `api/3`**, easy to switch.

### 2.2 Authentication Options (Jira Cloud)

1. **API Token (recommended for scripts)** — username = email, password = API token created at https://id.atlassian.com/manage-profile/security/api-tokens
2. **OAuth 2.0 (3LO)** — for user-facing apps
3. **PAT (Data Center)** — Personal Access Token for server instances

Header for token auth:
```
Authorization: Basic base64(email:api_token)
```
or with curl:
```
-u "email:api_token"
```

### 2.3 Important API Behavior — The `fields` Parameter

- Jira returns only a **subset of fields** by default (or all, depending on version).
- Use the `fields` query param to request exactly what we need — smaller payload, faster, deterministic.
- `expand` lets us pull **rendered** content (e.g. descriptions rendered to HTML) and transition/status info.

### 2.4 Rate Limits (Cloud)

- ~**500 requests per minute** per user (variable, documented as approximate).
- Respect 429 responses; add retry/backoff in the fetcher tool.

---

## 3. The Requests We Will Use

> Base URL pattern: `https://<your-site>.atlassian.net`

### 3.1 Get a Single Issue (CORE — the anchor)

```bash
# Jira Cloud (api/3)
curl -s -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/issue/PROJ-123?fields=summary,description,issuetype,status,priority,labels,components,fixVersions,acceptanceCriteria,customfield_10026&expand=renderedFields" \
  | jq .
```

```bash
# Jira Server/DC (api/2)
curl -s -u "USERNAME:PASSWORD" \
  "https://JIRA.YOURCORP.COM/rest/api/2/issue/PROJ-123?fields=summary,description,issuetype,status,priority&expand=renderedFields" \
  | jq .
```

**What we get:** key, id, summary, description, type, status, priority, labels, components, and any custom field that holds acceptance criteria.

### 3.2 Search Issues by JQL (find the issue if we only have a summary/keyword)

```bash
# Jira Cloud — JQL search
curl -s -u "EMAIL:API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"jql":"key = PROJ-123","fields":["summary","description","status","issuetype"]}' \
  "https://YOURSITE.atlassian.net/rest/api/3/search" \
  | jq .
```

**Also useful for:** pulling the **Epic**, **linked stories**, and all issues under a project for regression context.

### 3.3 Get Subtasks / Linked Issues (test scope expansion)

Jira **does not** return subtasks/links by default — they are **computed**, so request them explicitly:

```bash
curl -s -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/issue/PROJ-123?fields=summary,subtasks,issuelinks,parent&expand=renderedFields" \
  | jq .
```

- `subtasks` → array of {id, key, summary, status}
- `issuelinks` → outgoing/inward links (blocks, relates to, duplicates, etc.)
- `parent` → for stories: the epic this ticket belongs to

### 3.4 Comments (team context, dev notes, clarifications)

```bash
curl -s -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/issue/PROJ-123/comment?maxResults=100" \
  | jq .
```

### 3.5 Attachments (test data, specs, screenshots)

```bash
curl -s -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/issue/PROJ-123/attachments" \
  | jq .
```

### 3.6 List Issue Fields (discover which custom field holds "Acceptance Criteria")

```bash
curl -s -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/field" \
  | jq '.[] | {id, name, custom}'
```

> 🔍 **Key discovery:** Acceptance Criteria is often NOT a standard field. It may be:
> - inside the description text,
> - a custom field (`customfield_100XX`),
> - or only in the epic/confluence link.
> Our fetcher must **detect** it, not assume a hard-coded field ID.

### 3.7 Verify Credentials (cheap handshake, Phase 2)

```bash
curl -s -o /dev/null -w "%{http_code}" -u "EMAIL:API_TOKEN" \
  "https://YOURSITE.atlassian.net/rest/api/3/myself"
# 200 = auth OK; 401 = bad creds; 403 = no permission
```

---

## 4. Normalized Data Model (what we map INTO)

Whatever the API returns, we fold it into ONE deterministic intermediate JSON:

```json
{
  "key": "PROJ-123",
  "summary": "User can reset password via email link",
  "type": "Story",
  "status": "In Development",
  "priority": "High",
  "labels": ["auth", "p0"],
  "components": ["Web App"],
  "description": "As a user...",
  "acceptance_criteria": ["Given... When... Then..."],
  "parent_epic": "PROJ-100",
  "subtasks": ["PROJ-124", "PROJ-125"],
  "linked_issues": [{"key": "PROJ-200", "type": "blocks"}],
  "comments": ["Dev: covered by unit tests..."],
  "attachments": ["spec-v2.pdf"]
}
```

This is the **single contract** between the fetch layer and the plan-generation layer.

---

## 5. Constraints & Risks

| Constraint | Mitigation |
|---|---|
| Cloud `api/3` vs Server `api/2` differ | Detect via handshake (`/rest/api/3/serverInfo` vs `/rest/api/2/serverInfo`) + ask user |
| Acceptance criteria field is **not standard** | Auto-discover via `/field`; fall back to description parsing |
| Custom fields differ per project | Never hard-code; resolve at runtime from the fields list |
| Description may be ADF (Atlassian Document Format) JSON | Use `?expand=renderedFields` to get HTML, or strip ADF to plain text deterministically |
| API tokens leak risk | `.env` only; never commit; `.env.example` with placeholders |
| Rate limits (Cloud ~500 req/min) | Keep request count tiny (1-4 per run); add backoff on 429 |
| Issue may not exist / no permission | Check HTTP codes: 404 (missing), 401/403 (auth) → clear error messages |
| Tickets often lack explicit acceptance criteria | Derive test cases from description + type-specific heuristics; flag as "inferred" |
| LLM hallucination risk | LLM only **reformats** the fetched facts; never invents acceptance criteria from memory |

---

## 6. Research Notes / Resources

- Jira Cloud REST API v3 docs: Atlassian developer documentation (`developer.atlassian.com/cloud/jira/platform/rest/v3/`)
- API token creation: Atlassian account security settings
- JQL reference: `atlassian.com/software/jira/guides/jql/`
- The B.L.A.S.T. protocol requires deterministic Python tools (Layer 3) → the fetcher will be `requests`-based, not shell curl, in production; curl above is only for handshake/verification.

> **Next step:** Confirm with the user → Jira Cloud or Server, and whether acceptance criteria lives in a custom field or in description.
