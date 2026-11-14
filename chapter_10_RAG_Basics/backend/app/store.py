"""ChromaDB-backed vector store with a deliberately readable scoring layer.

Chroma reports *distance* (0 = identical, for cosine space). The UI wants a
*weight* where bigger means "more relevant", so every hit is exposed as::

    score = 1 - distance

Both numbers are returned, because the whole point of this chapter is to see
what the vector search is actually doing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

import chromadb
from chromadb.config import Settings as ChromaSettings

from .chunking import Chunk

_WORD = re.compile(r"[a-z0-9][a-z0-9_\-]{2,}")
_STOPWORDS = {
    "and", "are", "but", "can", "for", "from", "has", "have", "how", "into",
    "its", "not", "our", "out", "should", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "was", "were", "what", "when",
    "where", "which", "while", "who", "why", "will", "with", "you", "your",
}


def _tokens(text: str) -> list[str]:
    return [word for word in _WORD.findall(text.lower()) if word not in _STOPWORDS]


@dataclass
class Hit:
    rank: int
    id: str
    score: float
    distance: float
    page: int
    chars: int
    text: str
    matched_terms: list[str] = field(default_factory=list)

    def preview(self, limit: int = 400) -> str:
        flat = " ".join(self.text.split())
        if len(flat) <= limit:
            return flat
        return flat[: limit - 3].rstrip() + "..."

    def to_dict(self, preview_limit: int = 400) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "id": self.id,
            "score": round(self.score, 4),
            "distance": round(self.distance, 4),
            "page": self.page,
            "chars": self.chars,
            "text": self.text,
            "preview": self.preview(preview_limit),
            "matchedTerms": self.matched_terms,
        }


def _build_embedding_function(backend: str):
    """Resolve the embedding backend; fall back to Chroma's default on failure."""
    from chromadb.utils import embedding_functions

    if backend.startswith("ollama:"):
        model = backend.split(":", 1)[1] or "nomic-embed-text"
        try:
            return embedding_functions.OllamaEmbeddingFunction(
                url="http://localhost:11434/api/embeddings",
                model_name=model,
            )
        except Exception:  # pragma: no cover - optional extra
            pass
    return embedding_functions.DefaultEmbeddingFunction()


class VectorStore:
    def __init__(self, persist_dir: Path, collection_name: str, embedding_backend: str = "chroma-default"):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self.embedding_backend = embedding_backend
        self._client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
        )
        self._embed = _build_embedding_function(embedding_backend)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )
        self._source: dict[str, Any] = {}

    # ------------------------------------------------------------------ info
    @property
    def count(self) -> int:
        return self._collection.count()

    def stats(self) -> dict[str, Any]:
        return {
            "collectionName": self.collection_name,
            "chunkCount": self.count,
            "embeddingBackend": self.embedding_backend,
            **self._source,
        }

    # ---------------------------------------------------------------- writes
    def reset(self) -> None:
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:  # pragma: no cover - already gone
            pass
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self._embed,
            metadata={"hnsw:space": "cosine"},
        )
        self._source = {}

    def index(self, chunks: Sequence[Chunk], source_name: str, batch_size: int = 64) -> int:
        self.reset()
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            self._collection.add(
                ids=[f"chunk-{chunk.index:04d}" for chunk in batch],
                documents=[chunk.text for chunk in batch],
                metadatas=[
                    {"index": chunk.index, "page": chunk.page, "chars": chunk.chars}
                    for chunk in batch
                ],
            )
        self._source = {"sourceName": source_name, "sourcePages": None}
        return self.count

    # ----------------------------------------------------------------- reads
    def list_chunks(self, limit: int | None = None, offset: int = 0) -> tuple[int, list[dict[str, Any]]]:
        raw = self._collection.get(include=["documents", "metadatas"])
        rows: list[dict[str, Any]] = []
        for chunk_id, document, meta in zip(raw["ids"], raw["documents"], raw["metadatas"]):
            meta = meta or {}
            rows.append(
                {
                    "id": chunk_id,
                    "index": int(meta.get("index", 0)),
                    "page": int(meta.get("page", 0)),
                    "chars": int(meta.get("chars", len(document or ""))),
                    "text": document or "",
                }
            )
        rows.sort(key=lambda row: row["index"])
        for row in rows:
            flat = " ".join(row["text"].split())
            row["preview"] = flat if len(flat) <= 180 else flat[:177].rstrip() + "..."
        total = len(rows)
        window = rows[offset:] if limit is None else rows[offset : offset + limit]
        return total, window

    def search(self, query: str, top_k: int = 3) -> list[Hit]:
        if self.count == 0:
            return []
        result = self._collection.query(
            query_texts=[query],
            n_results=min(top_k, self.count),
            include=["documents", "metadatas", "distances"],
        )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        ids = (result.get("ids") or [[]])[0]

        wanted = {token for token in _tokens(query)}
        hits: list[Hit] = []
        for rank, (chunk_id, document, meta, distance) in enumerate(
            zip(ids, documents, metadatas, distances), start=1
        ):
            meta = meta or {}
            body = document or ""
            present = set(_tokens(body))
            hits.append(
                Hit(
                    rank=rank,
                    id=chunk_id,
                    score=max(0.0, min(1.0, 1.0 - float(distance))),
                    distance=float(distance),
                    page=int(meta.get("page", 0)),
                    chars=int(meta.get("chars", len(body))),
                    text=body,
                    matched_terms=sorted(wanted & present),
                )
            )
        return hits
