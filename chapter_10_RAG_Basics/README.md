# Chapter 10 — RAG Basics

A deliberately small, inspectable retrieval-augmented generation (RAG) app. It takes the
confidential PRD in [`docs/`](./docs), turns it into chunks, indexes those chunks in a local
vector database, and answers questions about it. The React UI exists to make every step of
that pipeline visible rather than hidden behind a framework.

```
PDF ──► extract text ──► chunk (size 800 / overlap 120) ──► embed ──► ChromaDB
                                                                         │
        question ──► embed ──► cosine similarity ──► top-K chunks ───────┘
                                                        │
                                                        ▼
                                          LLM answers using only those chunks
```

## Layout

| Path | What it is |
| --- | --- |
| [`docs/`](./docs) | Source PDF + `.env` (git-ignored) and `.env.example` |
| [`backend/app/config.py`](./backend/app/config.py) | Settings loaded from `docs/.env` |
| [`backend/app/chunking.py`](./backend/app/chunking.py) | PDF text extraction + overlapping-window chunking |
| [`backend/app/store.py`](./backend/app/store.py) | ChromaDB persistent store + the scoring layer |
| [`backend/app/llm.py`](./backend/app/llm.py) | DeepSeek (OpenAI-compatible) and Ollama clients |
| [`backend/app/main.py`](./backend/app/main.py) | FastAPI endpoints |
| `frontend/` | Vite + React UI |

## Setup

The backend runs on Python 3.10 (ChromaDB/ONNX wheels are not published for 3.14, which is
the system default here).

```powershell
cd chapter_10_RAG_Basics\backend
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Configuration lives in `docs\.env` (copy `docs\.env.example` to start). Required for answers:

```
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-chat
```

Search works without an LLM key; only the "Ask" panel needs one.

## Running

One command from `chapter_10_RAG_Basics`:

```powershell
.\run.ps1
```

Or two terminals:

```powershell
# terminal 1 — API on http://127.0.0.1:8000
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# terminal 2 — UI on http://localhost:5174
cd frontend; npm install; npm run dev
```

The backend indexes the PDF automatically on first start. Use the UI's **Re-ingest PDF**
button (or `POST /api/ingest`) after changing the chunk settings.

## API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | provider/model, embedding model, document + chunk counts |
| `POST /api/ingest` | re-extract, re-chunk and re-index the PDF |
| `GET /api/chunks?limit=&offset=` | the stored chunks, for the visualiser |
| `POST /api/search` `{query, topK}` | vector search with scores |
| `POST /api/ask` `{query, topK}` | retrieve-then-generate answer with citations |

## How the scoring works

ChromaDB is configured with `{"hnsw:space": "cosine"}`, so a query returns a **distance**:
`0` means the chunk and the question point in the same direction, `2` means the opposite.
Humans read similarity more easily than distance, so the API reports both:

```
score = 1 - distance        # 0..1, higher = more relevant
```

The `score` is a pure vector-similarity weight. It says nothing about whether the chunk
actually answers the question — which is exactly why the UI shows the raw chunks next to it.
The API also returns `matchedTerms` (keyword overlap between question and chunk) as a second,
non-vector signal to compare against the embedding score.

## Chunking

Text is extracted page by page with `pypdf`, whitespace-normalised, then concatenated with the
source page number tracked for every offset. A window of `CHUNK_SIZE` characters slides forward
`CHUNK_SIZE - CHUNK_OVERLAP` characters at a time; each cut is pulled back to the nearest natural
boundary (blank line, sentence end, newline, space) so chunks do not start mid-word.

Overlap matters: a requirement split across a chunk boundary would otherwise be invisible to
search in both halves. With the current PRD (7 pages, 10,658 characters) this produces 16 chunks
of 538–798 characters, and the final chunk ends exactly at the end of the document — no text is
dropped.

## Embeddings

The default embedding function is ChromaDB's built-in **all-MiniLM-L6-v2** ONNX model (~90 MB,
no PyTorch). It is small, fast, runs entirely offline after the first download, and is the least
friction way to demonstrate embeddings.

To swap it, set `EMBEDDING_BACKEND` in `docs\.env`:

| Value | Embedding |
| --- | --- |
| `chroma-default` | all-MiniLM-L6-v2 (ONNX) |
| `ollama:nomic-embed-text` | Nomic Embed via a local Ollama server |

Re-ingest after changing it — vectors from different models are not comparable, so a collection
built with one model must not be queried with another.

## Confidentiality

The source PDF is marked confidential, and the "Ask" panel sends the retrieved chunks to the
configured LLM provider (**DeepSeek**, a third-party API). Nothing leaves this machine during
ingestion, chunking, embedding or search — only `/api/ask` makes an outbound call.

To keep the document fully local, run the answer step against Ollama instead:

```
LLM_PROVIDER=ollama
OLLAMA_MODEL=gemma3:1b
```

`docs/.env` and `backend/.data/` are git-ignored, so neither the API key nor the PDF-derived
index is committed. The source PDF itself is **not** ignored — add it to `.gitignore` if it must
not leave this machine.
