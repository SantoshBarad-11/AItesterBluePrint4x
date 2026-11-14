"""Qdrant wrapper.

Two modes, identical API:

* ``QDRANT_MODE=server`` - the production Docker container on the droplet.
* ``QDRANT_MODE=local``  - the embedded client (no Docker, no daemon), which is
  what makes this chapter runnable on a laptop while still using the exact same
  collection layout, filters and score semantics as production.

Dense vectors only: the lexical arm is BM25 in ``sparse.py``, because the corpus
here is small enough to hold in memory and exact-token matching is the whole
point of that arm.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from qdrant_client import QdrantClient, models

from .config import Settings
from .schema import Chunk


class VectorStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.collection = settings.collection
        if settings.qdrant_mode == "server":
            self.client = QdrantClient(url=settings.qdrant_url)
        else:
            settings.qdrant_path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(settings.qdrant_path))

    # ------------------------------------------------------------- lifecycle
    def ensure_collection(self, dimension: int, recreate: bool = False) -> None:
        exists = self.client.collection_exists(self.collection)
        if exists and recreate:
            self.client.delete_collection(self.collection)
            exists = False
        if not exists:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=models.VectorParams(size=dimension, distance=models.Distance.COSINE),
            )

    def delete_collection(self) -> None:
        if self.client.collection_exists(self.collection):
            self.client.delete_collection(self.collection)

    @property
    def count(self) -> int:
        if not self.client.collection_exists(self.collection):
            return 0
        return int(self.client.count(self.collection, exact=True).count)

    @property
    def mode(self) -> str:
        return self.settings.qdrant_mode

    # ----------------------------------------------------------------- writes
    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[list[float]], batch_size: int = 64) -> int:
        written = 0
        for start in range(0, len(chunks), batch_size):
            batch_chunks = chunks[start : start + batch_size]
            batch_vectors = vectors[start : start + batch_size]
            self.client.upsert(
                collection_name=self.collection,
                points=models.Batch(
                    ids=[chunk.id for chunk in batch_chunks],
                    vectors=[list(vector) for vector in batch_vectors],
                    payloads=[chunk.payload() for chunk in batch_chunks],
                ),
                wait=True,
            )
            written += len(batch_chunks)
        return written

    def delete_doc_ids(self, doc_ids: Sequence[str]) -> int:
        if not doc_ids:
            return 0
        selector = models.FilterSelector(
            filter=models.Filter(
                must=[models.FieldCondition(key="doc_id", match=models.MatchAny(any=list(doc_ids)))]
            )
        )
        self.client.delete(collection_name=self.collection, points_selector=selector, wait=True)
        return len(doc_ids)

    # ------------------------------------------------------------------ reads
    def fetch(self, ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        if not ids:
            return {}
        records = self.client.retrieve(collection_name=self.collection, ids=list(ids), with_payload=True)
        return {str(record.id): dict(record.payload or {}) for record in records}

    def scroll_all(self, batch_size: int = 512) -> Iterator[tuple[str, dict[str, Any]]]:
        if not self.client.collection_exists(self.collection):
            return
        offset = None
        while True:
            records, offset = self.client.scroll(
                collection_name=self.collection,
                limit=batch_size,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            for record in records:
                yield str(record.id), dict(record.payload or {})
            if offset is None:
                break

    def search(
        self,
        vector: list[float],
        top_k: int,
        query_filter: dict[str, Any] | None = None,
    ) -> list[tuple[str, float, dict[str, Any]]]:
        if not vector or self.count == 0:
            return []
        payload_filter = self.build_filter(query_filter)
        limit = min(top_k, max(1, self.count))
        try:
            response = self.client.query_points(
                collection_name=self.collection,
                query=list(vector),
                limit=limit,
                query_filter=payload_filter,
                with_payload=True,
            )
            points = response.points
        except AttributeError:  # older qdrant-client
            points = self.client.search(
                collection_name=self.collection,
                query_vector=list(vector),
                limit=limit,
                query_filter=payload_filter,
                with_payload=True,
            )
        return [
            (str(point.id), float(point.score), dict(point.payload or {}))
            for point in points
        ]

    def count_by(self, key: str, value: str) -> int:
        if not self.client.collection_exists(self.collection):
            return 0
        result = self.client.count(
            self.collection,
            count_filter=models.Filter(
                must=[models.FieldCondition(key=key, match=models.MatchValue(value=value))]
            ),
            exact=True,
        )
        return int(result.count)

    @staticmethod
    def build_filter(query_filter: dict[str, Any] | None) -> models.Filter | None:
        if not query_filter:
            return None
        conditions: list[models.Condition] = []
        for key, value in query_filter.items():
            if value in (None, "", [], (), set()):
                continue
            if isinstance(value, list | tuple | set):
                conditions.append(
                    models.FieldCondition(key=key, match=models.MatchAny(any=[item for item in value]))
                )
            else:
                conditions.append(models.FieldCondition(key=key, match=models.MatchValue(value=value)))
        return models.Filter(must=conditions) if conditions else None
