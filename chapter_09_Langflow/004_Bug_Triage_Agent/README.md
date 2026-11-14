# 004 — Bug Triage Agent (React UI)

Lightweight light-mode chat UI that runs the Langflow **Bug Triage Agent** flow
(`AI4x_003_Bug_Triage_AI_Agent_Agentic_UI.json`) and renders the triage report.

```
browser  ──/api/triage──▶  Vite middleware  ──▶  Langflow /api/v1/run ──▶  Jira REST
           (no secrets)     (injects Jira auth)      API Request node
```

## Why the middleware

The flow's API Request node normally carries the Jira `Authorization` header
inline. This UI passes the issue key through instead:

- the Jira credential is read from `.env` **server-side only**, so it is never
  shipped to the browser or into a bundle;
- the browser never calls Jira or Langflow directly, so there is no CORS setup.

## Setup

```powershell
cd chapter_09_Langflow\004_Bug_Triage_Agent
Copy-Item .env.example .env     # then fill in the values
npm install
npm run dev                     # http://localhost:5173
```

`.env` must contain either `JIRA_EMAIL` + `JIRA_API_TOKEN`, or `JIRA_AUTH_BASIC`
(the raw base64 of `email:token`). Start Langflow first and confirm its URL
matches `LANGFLOW_URL` (default `http://localhost:7860`).

## Using it

Type an issue key (`KAN-14`, or prose like `triage KAN-14`) and press **▶ Run**.
The bot bubble shows the triage report as formatted markdown, with the Jira link,
elapsed time, a **Copy** button, and a collapsible raw Langflow response.

The header chip reports whether Langflow is reachable; a banner appears if Jira
credentials are not configured.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `LANGFLOW_URL` | `http://localhost:7860` | Langflow base URL |
| `LANGFLOW_FLOW` | flow UUID from the export | Flow to run |
| `LANGFLOW_API_NODE_ID` | `APIRequest-o0NkL` | Node whose URL/headers are tweaked |
| `LANGFLOW_API_KEY` | – | Only if Langflow auth is enabled |
| `JIRA_BASE_URL` | `https://sanaitester4x.atlassian.net` | Jira site |
| `JIRA_EMAIL`, `JIRA_API_TOKEN` | – | Jira API credential |
| `JIRA_AUTH_BASIC` | – | Alternative to the two above |

## Security note

The exported flow JSON still contains a hardcoded `Authorization: Basic …` token
inside its `curl_input` field. Treat that token as compromised: rotate it in
Atlassian and remove it from the flow export. `.env` is gitignored (`.env.example`
is not), so real credentials never need to be committed here.

## Build

```powershell
npm run build     # static assets in dist/
```

`npm run build` produces a static bundle with **no** backend, so `/api/*` is
unavailable there — keep using `npm run dev`, or front the middleware with your
own server if you need a production build.
