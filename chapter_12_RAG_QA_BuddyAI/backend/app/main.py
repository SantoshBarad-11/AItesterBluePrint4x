"""FastAPI service - the only entry point the chatbot UI talks to.

Ingestion runs on a background thread rather than inside the request: the first
run has to download and load ``BAAI/bge-m3`` (~2.3 GB) and embed the whole
corpus, which is minutes, not milliseconds. ``POST /api/ingest`` therefore
returns immediately and ``GET /api/ingest/status`` streams the progress log.
"""

from __future__ import annotations

import secrets
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .answer import Answerer, cache_key
from .config import BACKEND_DIR, PROJECT_ROOT, SETTINGS
from .embed import Embedder
from .pipeline import Pipeline
from .rerank import Reranker
from .retriever import Retriever
from .scheduler import IngestScheduler
from .sources import SOURCES, source_summary
from .state import State
from .store import VectorStore

MAX_LOG_LINES = 400


class Context:
    """Process-wide singletons: one model, one store, one state file."""

    def __init__(self) -> None:
        self.settings = SETTINGS
        self.store = VectorStore(self.settings)
        self.embedder = Embedder(self.settings)
        self.reranker = Reranker(self.settings)
        self.retriever = Retriever(self.settings, self.store, self.embedder, self.reranker)
        self.state = State(BACKEND_DIR / ".data" / "qabuddy.sqlite3")
        self.answerer = Answerer(self.settings)
        self.pipeline = Pipeline(self.settings, self.store, self.embedder, self.retriever, self.state)
        self.bm25_size = 0
        self.warm_error = ""

    def warm(self) -> None:
        if self.store.count:
            try:
                self.bm25_size = self.retriever.refresh_bm25()
            except Exception as error:
                self.warm_error = f"{type(error).__name__}: {error}"


class IngestJob:
    def __init__(self) -> None:
        self.running = False
        self.lines: list[str] = []
        self.result: dict[str, Any] | None = None
        self.error: str = ""
        self.started_at: float = 0.0
        self._lock = threading.Lock()

    def log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        with self._lock:
            self.lines.append(f"{stamp} {message}")
            if len(self.lines) > MAX_LOG_LINES:
                self.lines = self.lines[-MAX_LOG_LINES:]

    def start(self, context: Context, **kwargs: Any) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
            self.lines = []
            self.result = None
            self.error = ""
            self.started_at = time.time()

        def work() -> None:
            try:
                result = context.pipeline.ingest(progress=self.log, **kwargs)
                context.bm25_size = int(result.get("bm25Size", 0))
                with self._lock:
                    self.result = result
            except Exception as error:  # surfaced in the UI, not swallowed
                self.log(f"FAILED: {type(error).__name__}: {error}")
                with self._lock:
                    self.error = f"{type(error).__name__}: {error}"
            finally:
                with self._lock:
                    self.running = False

        threading.Thread(target=work, name="ingest", daemon=True).start()
        return True

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self.running,
                "lines": list(self.lines),
                "result": self.result,
                "error": self.error,
                "elapsedSeconds": round(time.time() - self.started_at, 1) if self.started_at else 0.0,
            }


CONTEXT = Context()
JOB = IngestJob()
SCHEDULER = IngestScheduler(
    trigger=lambda: JOB.start(CONTEXT, incremental=True),
    interval_minutes=SETTINGS.ingest_interval_minutes,
    enabled=SETTINGS.scheduler_enabled,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    CONTEXT.warm()
    SCHEDULER.start()
    try:
        yield
    finally:
        SCHEDULER.stop()
        CONTEXT.state.close()


app = FastAPI(title="QABuddy.ai", version="0.1.0", lifespan=lifespan)


def _supplied_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("x-api-key", "").strip()


@app.middleware("http")
async def enforce_token(request: Request, call_next):
    """Shared-token gate for every ``/api`` route.

    The index holds PRDs, bug history and internal source code, so exposing the API
    without a token is only acceptable on localhost - which is why the default is
    empty and the deployment notes insist you set it. Comparison is constant-time so
    the token cannot be recovered by timing.
    """
    token = CONTEXT.settings.api_token
    if token and request.url.path.startswith("/api") and request.method != "OPTIONS":
        supplied = _supplied_token(request)
        if not supplied or not secrets.compare_digest(supplied, token):
            return JSONResponse({"detail": "invalid or missing API token"}, status_code=401)
    return await call_next(request)


# Registered after the gate on purpose. Starlette wraps middleware in reverse
# registration order, so the last one added is the outermost, and CORS must be
# outside the gate: a 401 that short-circuits before CORS runs goes out without an
# `Access-Control-Allow-Origin` header, and the browser then reports a CORS failure
# instead of an auth failure - so it never shows the token prompt.
#
# Origins come from CORS_ORIGINS so a split deployment (UI on Vercel, API on a
# droplet) can be allowed without editing code.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(SETTINGS.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- request models
class AskRequest(BaseModel):
    question: str
    topK: int | None = None
    sourceTypes: list[str] | None = None
    useCache: bool = True


class SearchRequest(BaseModel):
    query: str
    topK: int | None = None
    sourceTypes: list[str] | None = None


class IngestRequest(BaseModel):
    sources: list[str] | None = None
    incremental: bool = True
    recreate: bool = False
    force: bool = False


# ---------------------------------------------------------------------- routes
@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = CONTEXT.settings
    return {
        "status": "ok",
        "chunkCount": CONTEXT.store.count,
        "bm25Size": CONTEXT.bm25_size,
        "collection": settings.collection,
        "qdrantMode": settings.qdrant_mode,
        "embeddingModel": settings.embedding_model,
        "rerankerModel": settings.reranker_model,
        "rerankerStatus": CONTEXT.reranker.status,
        "llm": settings.llm_label,
        "llmReady": settings.llm_ready,
        "authEnabled": settings.auth_enabled,
        "scheduler": SCHEDULER.status(),
        "retrieval": {
            "denseTopK": settings.dense_top_k,
            "sparseTopK": settings.sparse_top_k,
            "rrfK": settings.rrf_k,
            "rerankTopN": settings.rerank_top_n,
            "finalK": settings.final_k,
            "maxChunksPerSource": settings.max_chunks_per_source,
        },
        "warmError": CONTEXT.warm_error,
    }


@app.get("/api/sources")
def sources() -> dict[str, Any]:
    summary = source_summary()
    for entry in summary:
        # Count by folder, not by source_type: one folder can contribute several
        # chunk types (test cases also produce module rollups), and the number the
        # UI shows should be everything that folder put into the index.
        entry["chunks"] = (
            CONTEXT.store.count_by("source_name", str(entry["folder"])) if CONTEXT.store.count else 0
        )
    return {"sources": summary, "chunkCount": CONTEXT.store.count}


@app.get("/api/stats")
def stats() -> dict[str, Any]:
    return {
        "chunkCount": CONTEXT.store.count,
        "bm25Size": CONTEXT.bm25_size,
        "runs": CONTEXT.state.last_runs(5),
        "recentQueries": CONTEXT.state.recent_queries(10),
    }


@app.post("/api/search")
def search(request: SearchRequest) -> dict[str, Any]:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="query is required")
    started = time.perf_counter()
    hits, debug = CONTEXT.retriever.search(
        request.query, request.topK, _filters(request.sourceTypes)
    )
    return {
        "hits": [hit.to_dict() for hit in hits],
        "debug": debug,
        "latencyMs": int((time.perf_counter() - started) * 1000),
    }


@app.post("/api/ask")
def ask(request: AskRequest) -> dict[str, Any]:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is required")

    started = time.perf_counter()
    filters = _filters(request.sourceTypes)
    key = cache_key(question, filters, CONTEXT.settings.model)

    if request.useCache:
        cached = CONTEXT.state.get_cached_answer(key)
        if cached:
            cached["cached"] = True
            cached["latencyMs"] = int((time.perf_counter() - started) * 1000)
            return cached

    hits, debug = CONTEXT.retriever.search(question, request.topK, filters)
    result = CONTEXT.answerer.answer(question, hits)
    latency_ms = int((time.perf_counter() - started) * 1000)
    payload = {
        **result,
        "question": question,
        "hits": [hit.to_dict() for hit in hits],
        "debug": {**debug, "filters": filters},
        "cached": False,
        "latencyMs": latency_ms,
        "model": CONTEXT.settings.model if result["mode"] == "llm" else None,
    }
    if result["mode"] == "llm":
        CONTEXT.state.cache_answer(key, question, {**payload, "cached": False})
    CONTEXT.state.log_query(question, str(result["answer"])[:500], len(hits), latency_ms, filters)
    return payload


@app.post("/api/ingest")
def ingest(request: IngestRequest) -> dict[str, Any]:
    if JOB.running:
        return {"started": False, "reason": "an ingest run is already in progress", **JOB.status()}
    unknown = [key for key in (request.sources or []) if key not in {spec.key for spec in SOURCES}]
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown source key(s): {', '.join(unknown)}")
    JOB.start(
        CONTEXT,
        source_keys=request.sources,
        incremental=request.incremental,
        recreate=request.recreate,
        force=request.force,
    )
    return {"started": True, **JOB.status()}


@app.get("/api/ingest/status")
def ingest_status() -> dict[str, Any]:
    return JOB.status()


@app.get("/api/scheduler")
def scheduler_status() -> dict[str, Any]:
    """Phase 2: when the hourly auto-ingestion last ran and when it runs next."""
    return SCHEDULER.status()


@app.post("/api/scheduler/run")
def scheduler_run_now() -> dict[str, Any]:
    """Fire an out-of-band run without waiting for the interval."""
    started = SCHEDULER.run_now("manual")
    return {"started": started, **SCHEDULER.status()}


@app.get("/api/documents")
def documents(limit: int = 200) -> dict[str, Any]:
    """The ingestion registry - what is indexed, and when."""
    rows = [
        {
            "docId": record["doc_id"],
            "sourceKey": record["source_key"],
            "sourceType": record["source_type"],
            "path": record["path"],
            "chunkCount": record["chunk_count"],
            "indexedAt": record["indexed_at"],
        }
        for record in CONTEXT.state.known_documents().values()
    ]
    rows.sort(key=lambda row: row["indexedAt"], reverse=True)
    return {"count": len(rows), "documents": rows[:limit]}


@app.get("/api/chunks")
def chunks(sourceType: str | None = None, limit: int = 50) -> dict[str, Any]:
    """Browse indexed chunks - the teaching view of what actually got embedded."""
    collected: list[dict[str, Any]] = []
    for point_id, payload in CONTEXT.store.scroll_all():
        if sourceType and payload.get("source_type") != sourceType:
            continue
        collected.append(
            {
                "id": point_id,
                "sourceType": payload.get("source_type"),
                "docId": payload.get("doc_id"),
                "reference": payload.get("symbol") or payload.get("section") or payload.get("doc_title"),
                "chars": payload.get("char_count"),
                "text": payload.get("text", ""),
            }
        )
        if len(collected) >= limit:
            break
    return {"count": len(collected), "chunks": collected}


def _filters(source_types: list[str] | None) -> dict[str, Any] | None:
    if not source_types:
        return None
    return {"source_type": source_types}


# ------------------------------------------------------------------- frontend
_DIST = PROJECT_ROOT / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="ui")
else:

    @app.get("/")
    def root() -> Any:
        return RedirectResponse("http://127.0.0.1:5175/")
