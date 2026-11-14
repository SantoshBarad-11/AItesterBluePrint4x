"""FastAPI surface for the Chapter 10 RAG explorer.

Endpoints
---------
GET  /api/health              service + index status
POST /api/ingest              (re)extract, chunk and index the PDF
GET  /api/chunks              inspect the stored chunks
POST /api/search              top-N vector search with scores
POST /api/ask                 retrieve-then-generate answer with citations
"""

from __future__ import annotations

import re
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import chunking, llm
from .config import DATA_DIR, Settings
from .store import VectorStore

_CITATION = re.compile(r"\[(\d+)\]")

SETTINGS: Settings | None = None
STORE: VectorStore | None = None
LAST_INGEST: dict[str, Any] = {}


def _settings() -> Settings:
    if SETTINGS is None:
        raise HTTPException(status_code=503, detail="Backend is still starting up")
    return SETTINGS


def _store() -> VectorStore:
    if STORE is None:
        raise HTTPException(status_code=503, detail="Vector store is unavailable")
    return STORE


def run_ingest() -> dict[str, Any]:
    settings = _settings()
    store = _store()
    if settings.pdf_path is None:
        raise HTTPException(status_code=404, detail="No PDF found under chapter_10_RAG_Basics/docs/")

    started = time.perf_counter()
    pages = chunking.extract_pages(settings.pdf_path)
    chunks = chunking.build_chunks(pages, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise HTTPException(status_code=422, detail="No text could be extracted from the PDF")
    indexed = store.index(chunks, settings.pdf_name)
    duration_ms = round((time.perf_counter() - started) * 1000, 1)

    payload = {
        "pdf": str(settings.pdf_path),
        "pdfName": settings.pdf_name,
        "pages": [
            {"number": page.number, "chars": len(page.text), "text": page.text} for page in pages
        ],
        "pageCount": len(pages),
        "chunks": [
            {
                "id": f"chunk-{chunk.index:04d}",
                "index": chunk.index,
                "page": chunk.page,
                "chars": chunk.chars,
                "start": chunk.start,
                "end": chunk.end,
                "text": chunk.text,
                "preview": chunk.preview(),
            }
            for chunk in chunks
        ],
        "stats": {
            "documentChars": sum(len(page.text) for page in pages),
            "chunkCount": indexed,
            "chunkSize": settings.chunk_size,
            "chunkOverlap": settings.chunk_overlap,
            "avgChunkChars": round(sum(c.chars for c in chunks) / len(chunks), 1),
        },
        "durationMs": duration_ms,
    }
    LAST_INGEST.clear()
    LAST_INGEST.update(payload)
    return payload


@asynccontextmanager
async def lifespan(_: FastAPI):
    global SETTINGS, STORE
    SETTINGS = Settings.load()
    STORE = VectorStore(DATA_DIR / "chroma", SETTINGS.collection_name, SETTINGS.embedding_backend)
    if STORE.count == 0 and SETTINGS.pdf_path is not None:
        try:
            run_ingest()
        except Exception as exc:  # keep the API reachable so the UI can show the error
            print(f"[ingest] startup ingestion failed: {exc}")
    yield


app = FastAPI(title="Chapter 10 RAG Basics", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    topK: int | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = _settings()
    store = _store()
    return {
        "ok": True,
        "provider": settings.provider,
        "model": settings.model,
        "llmReady": settings.llm_ready,
        "embedding": settings.embedding_label,
        "embeddingBackend": settings.embedding_backend,
        "pdfName": settings.pdf_name,
        "docCount": 1 if store.count else 0,
        "chunkCount": store.count,
        "collectionName": settings.collection_name,
        "chunkSize": settings.chunk_size,
        "chunkOverlap": settings.chunk_overlap,
        "topK": settings.top_k,
    }


@app.post("/api/ingest")
def ingest() -> dict[str, Any]:
    return run_ingest()


@app.get("/api/chunks")
def chunks(limit: int | None = None, offset: int = 0) -> dict[str, Any]:
    settings = _settings()
    total, rows = _store().list_chunks(limit=limit, offset=max(0, offset))
    return {
        "total": total,
        "offset": max(0, offset),
        "chunkSize": settings.chunk_size,
        "chunkOverlap": settings.chunk_overlap,
        "chunks": rows,
    }


@app.post("/api/search")
def search(request: SearchRequest) -> dict[str, Any]:
    settings = _settings()
    store = _store()
    started = time.perf_counter()
    hits = store.search(request.query, request.topK or settings.top_k)
    return {
        "query": request.query,
        "topK": request.topK or settings.top_k,
        "tookMs": round((time.perf_counter() - started) * 1000, 1),
        "results": [hit.to_dict() for hit in hits],
    }


@app.post("/api/ask")
def ask(request: SearchRequest) -> dict[str, Any]:
    settings = _settings()
    store = _store()
    started = time.perf_counter()
    hits = store.search(request.query, request.topK or settings.top_k)
    try:
        text, usage = llm.answer(settings, request.query, hits)
    except llm.LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # provider/network errors surface as 502 for the UI
        raise HTTPException(status_code=502, detail=f"{type(exc).__name__}: {exc}") from exc

    cited = sorted({int(match) for match in _CITATION.findall(text)})
    return {
        "query": request.query,
        "answer": text,
        "citations": [
            hit.to_dict() for hit in hits if hit.rank in cited
        ] or [hit.to_dict() for hit in hits],
        "usedCitations": cited,
        "results": [hit.to_dict() for hit in hits],
        "provider": settings.provider,
        "model": settings.model,
        "usage": usage,
        "tookMs": round((time.perf_counter() - started) * 1000, 1),
    }
