# Chapter 12 — QABuddy.ai

A self-hosted, multi-source **Hybrid RAG** (retrieval-augmented generation) assistant for QA
engineers. Ask one question, get one answer that is grounded in your Selenium and Playwright
frameworks, your test-case repository, your JIRA bug history, your PRDs, your CI logs and your
meeting notes — and carries a citation for every claim.

```
ingest   Data/<source> → connector → parser → normalise → chunk → embed → Qdrant
                        + every file's hash is recorded, so re-runs only touch what changed

ask      question → query expansion ─┬─ dense top-50   (bge-m3, Qdrant cosine) ─┐
                                     └─ lexical top-50 (BM25, code-aware)       ─┘
         → reciprocal rank fusion → cross-encoder rerank → 6 chunks (max 2 per source)
         → LLM with a strict citation contract → answer + [S1]…[S6] + the evidence
         → answer cached in SQLite (token efficiency)
```

## Stack (and why)

| Layer | Choice | Why this one |
|---|---|---|
| Embedding | **BAAI/bge-m3** (MIT, 1024-d, 8192 tokens) | One model covers prose, code, logs and CSV text; the long context fits a whole PRD section or stack trace; dense + lexical behaviour from a single artefact. Runs on CPU. |
| Reranker | **BAAI/bge-reranker-v2-m3** (MIT) | Biggest single quality lever: hybrid retrieval optimises recall, the cross-encoder fixes precision. Degrades to RRF order if it cannot load. |
| Vector DB | **Qdrant** (Apache-2.0) | Payload filters (`source_type`, `ticket_key`, `repo`, `module`), one container, snapshots for backup. Runs embedded (`local`, no Docker) for development and as a server in production — same code path. |
| Lexical arm | BM25 (`app/sparse.py`) | Semantic search cannot find `QAB-102`, `//h6` or a build number. Code-aware tokenizer keeps identifiers whole *and* emits their camelCase parts. |
| Fusion | Reciprocal rank fusion, k=60 | Cosine is bounded and BM25 is not, so rank-based fusion is stable across query shapes. |
| Generation | any OpenAI-compatible endpoint (DeepSeek / OpenAI / Ollama) | Retrieval works with no key at all — the answer layer falls back to extractive passages. |

## Chunking rules

There is no single correct chunk size; **the chunk must equal the smallest unit that can still
answer a question alone.** Overlap helps prose and actively harms structured rows.

| Source | Unit | Overlap | Notes |
|---|---|---|---|
| Code | class → method (brace matching; `ast` for Python) | 0 | Every chunk is prefixed with `repo / path :: Class.method` — without the breadcrumb the embedding cannot tell where the code came from |
| Test cases | **1 spreadsheet row = 1 chunk** | **0** | Overlap would duplicate rows and cite the wrong test case. One extra rollup chunk per module |
| JIRA | 1 ticket (+1 for its comment thread) | 0 | A ticket is already the natural answer unit |
| Markdown / PDF | heading or section block (500–750 tokens) | 12–15% | PDF page furniture is stripped and word-per-line layouts are reflowed; page numbers kept for citation |
| Transcripts | speaker turns | ~80 tokens | A chunk never splits a speaker mid-sentence; timestamps move to metadata |
| Lucid exports | rebuilt as `Node → Node` sentences | 0 | A raw CSV row (`20,Line,,1,,,2,3,…`) embeds to nothing |
| Jenkins logs | **failure blocks only**, raw log stays on disk | 0 | Each failure gets a normalised signature, which is what makes flaky detection possible later |

Normalisation applied to everything: NFKC unicode (PDF ligatures → `fi`), ANSI stripping,
whitespace collapsing, timestamp normalisation, PII/credential redaction, and a QA glossary that
expands both the query and the index (`TC` ↔ `test case`, `RTM`, `RCA`, `POM`, `PRD`, `flaky`,
`VWO`, …).

## Data sources

`Data/` holds one folder per source. Every folder is read by the parser in
[app/sources.py](backend/app/sources.py) — adding source #11 is one row in that registry.

| # | Folder | Parser | Phase |
|---|---|---|---|
| 1 | `01_JIRA_Tickets` | `tickets` | 1 |
| 2 | `02_Company_Docs` | `prose` (PDF/MD) | 1 |
| 3 | `03_Meeting_Notes` | `transcript` (VTT/SRT/txt) | 1 |
| 4 | `04_Lucid_charts` | `diagram` | 1 |
| 5 | `05_PRD_SRS_BRD_FRDs` | `prose` (PDF) | 1 |
| 6 | `06_Figma_Desings` | — | 2 |
| 7 | `06_Jenkins_Logs` | `logs` (console + Surefire XML) | 1 |
| 8 | `07_Source_Codes` | `code` | 1 |
| 9 | `08_Test_Cases` | `testcases` (CSV/XLSX) | 1 |

## Quickstart

```powershell
# 1. backend environment (Python 3.10–3.12; 3.14 has no torch wheels yet)
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. configuration
copy .env.example .env
#    - DEEPSEEK_API_KEY (or OPENAI_*, or a local Ollama) enables written answers
#    - QABUDDY_API_TOKEN protects /api; generate one with
#      python -c "import secrets; print(secrets.token_urlsafe(32))"

# 3. index the Data/ folder
.\.venv\Scripts\python.exe ingest.py --recreate

# after changing any parser, re-embed the affected sources even though the files
# themselves are unchanged (hashes alone would skip them)
.\.venv\Scripts\python.exe ingest.py --sources jenkins --force

# 4. unit tests (fast - no models are loaded)
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest

# 5. frontend
cd ..\frontend
npm install
```

Then, from the chapter root:

```powershell
.\run.ps1                 # API on :8012, UI on :5175, opens the browser
.\run.ps1 -Ingest         # incremental re-index, then start
.\run.ps1 -List           # show the source registry
```

The first run downloads `BAAI/bge-m3` (~2.3 GB) and `bge-reranker-v2-m3` (~2.3 GB) into the
Hugging Face cache. Everything after that is incremental.

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/ask` | `{question, topK?, sourceTypes?}` → answer, citations, retrieved chunks, retrieval debug, token usage |
| `POST /api/search` | Retrieval only — useful for tuning without spending tokens |
| `GET /api/sources` | Registry with per-source chunk counts (and which folders are missing) |
| `GET /api/health` | Models, chunk counts, reranker status, retrieval configuration |
| `GET /api/stats` | Ingestion runs and recent questions |
| `POST /api/ingest` | Start an ingest on a background thread (the first run downloads models, so it cannot be a blocking request) |
| `GET /api/ingest/status` | Progress log for that thread |
| `GET /api/scheduler` | Phase 2: when auto-ingestion last ran and when it runs next |
| `POST /api/scheduler/run` | Fire an out-of-band run without waiting for the interval |
| `GET /api/documents`, `GET /api/chunks` | What is indexed, and the chunks themselves |

## Access control

Set `QABUDDY_API_TOKEN` and every `/api` route requires it. The UI prompts for the token and
stores it in `localStorage`, sending it as `Authorization: Bearer <token>` (an `X-API-Key`
header works too). Comparison is constant-time, and the token never appears in a URL where it
would land in an access log.

An empty token disables the check entirely, which is only defensible on localhost — the index
holds PRDs, bug history, internal source code and meeting notes. **Set it before the droplet is
reachable from the network.** The UI shows which mode it is in, so an open deployment is visible
rather than silent.

## Phase 2 — hourly auto-ingestion (built)

`app/scheduler.py` runs inside the API process and calls the same
`Pipeline.ingest(incremental=True)` the CLI uses, every `INGEST_INTERVAL_MINUTES` (default 60).
The hard part was never the timer — it is knowing what changed, and the content-hash registry in
SQLite already answers that: an unchanged corpus re-indexes in ~700 ms and re-embeds nothing.

```
GET  /api/scheduler        # enabled, interval, last run, next run, recent history
POST /api/scheduler/run    # run now
```

Two operational notes:

- **One process only.** The timer lives in the API process, so running several uvicorn workers
  would run several schedulers. `docker/Dockerfile` therefore starts a single worker.
- **Scaling out?** Set `SCHEDULER_ENABLED=false` and drive it externally instead:

  ```
  0 * * * * curl -fsS -X POST -H "Authorization: Bearer $QABUDDY_API_TOKEN" \
               http://127.0.0.1:8012/api/ingest -d '{"incremental": true}'
  ```

A run that overruns the interval is skipped, not stacked, and every run is recorded in
`ingest_runs` with its file and chunk counts.

**Still Phase 2, not built:** Figma ingestion, and per-source delta detection for live JIRA
(`JQL updated >= -1h`) and the Jenkins API. Both plug into the same pipeline; the connectors are
what is missing.

## Deployment

There are two supported shapes. Pick one.

### A. Split: UI on Vercel, API on a droplet (current)

The chat UI is a static build, so it deploys anywhere. The backend cannot: it loads ~6.5 GB of
model weights (bge-m3 4.3 GB + reranker 2.2 GB), needs a persistent disk for Qdrant and the
ingest registry, needs tens of minutes of CPU for a re-index, and needs a long-lived process for
the hourly scheduler. Vercel's function limits (2 GB memory on Hobby, 4 GB on Pro; 300 s default
duration) rule all four out.

Deployed UI: https://qabuddy-chi.vercel.app

Point it at your API in two steps:

```powershell
# 1. allow the Vercel origin on the API (backend/.env on the droplet), then restart the API
#    CORS_ORIGINS=https://qabuddy-chi.vercel.app

# 2. tell the UI where the API lives, then redeploy
cd frontend
vercel env add VITE_API_BASE production   # paste https://api.your-domain.com
vercel deploy --prod --yes
```

`VITE_API_BASE` is inlined at build time, so changing it needs a new deployment. Leave it unset
for local development - requests go to `/api` and the Vite proxy forwards them, which means no
CORS in dev. The API is still protected by `QABUDDY_API_TOKEN`; CORS only decides which browser
origins may call it.

Two things to get right on the droplet:

- **The API must be HTTPS.** The UI is served over `https://`, and browsers block a script from
  calling an `http://` origin as mixed content. Point Caddy at a subdomain (the compose stack
  already does), and make sure it does not strip CORS response headers.
- **Set `CORS_ORIGINS` in `backend/.env` on the droplet**, not in the compose file - compose reads
  it through `env_file`, so it stays out of version control along with the other secrets.

### B. Single host: docker compose on the droplet

`docker/docker-compose.yml` runs Qdrant, the API (CPU torch, models cached in a volume, `Data/`
mounted read-only, secrets from `backend/.env` via `env_file`) and Caddy for TLS. The UI is built
in a Node 22 stage and baked in, so one port serves both frontend and API - no CORS needed. Sized
for a 4 vCPU / 8 GB droplet: this corpus is ~700 chunks, and 5,000 test cases plus full logs still
lands in the low thousands, which CPU handles comfortably.

```powershell
cd docker
docker compose up -d --build
```

**This stack has never been built.** Docker is not installed on the development machine, so
treat the first `up` as a debugging pass rather than a formality — the models cache in a volume,
so a rebuild does not re-download 4.6 GB.

## Evaluation

```powershell
cd tests
.\..\backend\.venv\Scripts\python.exe eval.py --top-k 6
```

30 golden questions across all ten sources, each naming the artefacts that must be retrieved.
Reports recall@k, top-1 accuracy and MRR, and lists the questions that missed — that is what
turns "the RAG feels better" into a number.

Measured against this corpus (708 chunks), with the reranker off:

| Metric | Result |
|---|---|
| recall@6 | **100%** (30/30) |
| top-1 accuracy | **83.3%** |
| MRR | **0.897** |

Every question that was not rank 1 still had the right artefact inside the top 6, which is what
the generator needs. Those misses are about *ordering*, not *reach* — "which login test cases
are not automated yet" does retrieve the test cases, just behind the meeting notes discussing them.

### Does the reranker earn its keep?

Same corpus, same queries, only `RERANK_ENABLED` changed:

| Question | RRF-only | With bge-reranker-v2-m3 |
|---|---|---|
| Why is testLoginPositiveVWO flaky? | QAB-102 at rank 1 (d1/b1) | QAB-102 at rank 1, score 0.9802 |
| Which login test cases are not automated yet? | test case chunk at rank 4 | TC-LOGIN-003 and TC-LOGIN-004 at ranks 1–2 |
| Why did the Selenium build 142 fail? | Jenkins log at rank 2 | Jenkins log pushed to rank 4, behind a meeting note |

The effect is real but not uniform: it wins clearly on the semantic question, ties on the
keyword question, and loses ground on the third. With 100% recall@6 either way, on *this*
corpus the reranker buys ordering rather than reach — which is why it stays the production
default and is off on the 8 GB development laptop (below).

## Performance (measured, not estimated)

Sample corpus: 708 chunks, 124 files, on an 8 GB / 4-core laptop with no GPU.

| Stage | RRF-only | With bge-reranker-v2-m3 |
|---|---|---|
| Query embedding (bge-m3) | 0.7–4 s | 2–20 s |
| BM25 | ~30 ms | ~30 ms |
| Cross-encoder over 12–30 candidates | — | 24–45 s |
| **Total per question (warm)** | **~1–2 s** | **~30–40 s** |

Two 568M-parameter models do not fit comfortably alongside an IDE in 8 GB, so the reranker is
partly paged out and pays a heavy penalty for it. First load is a one-time cost (the two model
downloads took ~9 minutes here); incremental re-indexing of unchanged data takes 683 ms.

Levers, in order of effect:

1. **`RERANK_TOP_N`** — the safe lever. 30 → 12 roughly halves the stage.
2. **`RERANK_ENABLED=false`** — ~1–2 s per question; see the quality comparison above.
3. **ONNX int8 export of the reranker** — typically 2–4x on CPU.
4. More vCPU/RAM on the droplet, or a GPU droplet if you also self-host the generator LLM.

**Do not truncate passages to buy speed.** With `RERANK_MAX_CHARS=600` the correct ticket
dropped *below* a meeting note for the flaky-test question, because the evidence the
cross-encoder was weighing sat in the discarded part. Pool size is the safe lever, and
truncation is off by default for that reason.

`backend/.env` on this machine ships with `RERANK_ENABLED=false` and `RERANK_TOP_N=12`;
`.env.example` and `docker/` keep the approved stack enabled.

### Unit tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest        # 42 tests, no models loaded, ~2 s
```

They cover the rules that decide whether a question is answerable at all: test-case row
atomicity, JIRA tab-delimited fields, transcript speaker turns, brace-matched code symbols, PDF
reflow, BM25 tokenisation, RRF fusion and source-balanced context selection. Several of them are
regression tests for bugs found while building — the comments say which.

## Known gaps

- `Data/08_Test_Cases/testdata_sample.csv` is 18 sample rows. The real ~5,000-row export replaces
  it (any `.csv`/`.xlsx` in that folder is picked up).
- JIRA ingestion is currently file-based (the markdown exports). Live ingestion needs either the
  REST API + JQL (best for backfill and deltas) or the MCP connection (best for interactive chat
  lookups); both plug into the same `tickets` parser.
- Flaky-test detection needs many builds. Three sample logs demonstrate the failure-signature
  extraction; the ranking becomes useful once the Jenkins API is wired in.
- Figma ingestion is not built. The folder is reserved and excluded from Phase 1 by design.
- `06_Figma_Desings` (sic) and the duplicate `06_` prefix were left untouched — renaming your
  data folders should be your call, not the pipeline's.
- **The embedded Qdrant store is single-process.** `ingest.py` cannot open the collection while
  the API is running (`Storage folder ... is already accessed by another instance`). Use the
  *re-index now* button in the UI, `POST /api/ingest`, or stop the API first. Set
  `QDRANT_MODE=server` for true concurrent access — which is what `docker/` does.
- **Code chunking is heuristic.** Braces are matched with string/comment awareness, but a class
  nested more than one level deep, or a file that fails to parse (Python falls back to `ast`), is
  summarised at file level rather than method level.
