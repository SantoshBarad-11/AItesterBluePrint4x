"""Hybrid retrieval: dense + BM25 fused with reciprocal rank fusion, then reranked.

Why RRF instead of blending the two score scales: cosine similarity is bounded
and BM25 is unbounded, so any weighted sum needs per-query normalisation that
breaks the moment a query has no lexical match at all. RRF only looks at *rank*,
which makes it stable across query shapes - and it is what the production
retrieval stacks use.
"""

from __future__ import annotations

import time
from typing import Any

from .config import Settings
from .embed import Embedder
from .normalize import expand_query
from .rerank import Reranker
from .schema import Hit
from .sparse import BM25
from .store import VectorStore


class Retriever:
    def __init__(
        self,
        settings: Settings,
        store: VectorStore,
        embedder: Embedder,
        reranker: Reranker,
    ) -> None:
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.reranker = reranker
        self.bm25 = BM25()

    # ------------------------------------------------------------- index side
    def refresh_bm25(self) -> int:
        """Rebuild the lexical index from the vector store (single source of truth)."""
        ids: list[str] = []
        texts: list[str] = []
        for point_id, payload in self.store.scroll_all():
            text = str(payload.get("text", ""))
            if text:
                ids.append(point_id)
                texts.append(text)
        self.bm25.index(ids, texts)
        return self.bm25.size

    # ------------------------------------------------------------ query side
    def search(
        self,
        query: str,
        top_k: int | None = None,
        filters: dict[str, Any] | None = None,
    ) -> tuple[list[Hit], dict[str, Any]]:
        settings = self.settings
        expanded = expand_query(query)
        debug: dict[str, Any] = {"query": query, "expandedQuery": expanded}
        timings: dict[str, int] = {}

        started = time.perf_counter()
        dense = self.store.search(
            self.embedder.embed_query(expanded), settings.dense_top_k, filters
        )
        timings["denseMs"] = int((time.perf_counter() - started) * 1000)
        debug["denseCandidates"] = len(dense)

        started = time.perf_counter()
        sparse_pairs = self.bm25.search(expanded, settings.sparse_top_k)
        sparse_payloads = self.store.fetch([point_id for point_id, _ in sparse_pairs])
        timings["sparseMs"] = int((time.perf_counter() - started) * 1000)
        debug["sparseCandidates"] = len(sparse_pairs)

        rrf: dict[str, float] = {}
        payloads: dict[str, dict[str, Any]] = {}
        dense_rank: dict[str, int] = {}
        sparse_rank: dict[str, int] = {}
        dense_score: dict[str, float] = {}
        sparse_score: dict[str, float] = {}

        for point_id, score, payload in dense:
            # The store is asked to filter, but re-checking here keeps the filter
            # contract true even if a chunk predates a metadata field. ~50 compares.
            if not _matches(payload, filters):
                continue
            rank = len(dense_rank) + 1
            dense_rank[point_id] = rank
            dense_score[point_id] = score
            payloads[point_id] = payload
            rrf[point_id] = rrf.get(point_id, 0.0) + 1.0 / (settings.rrf_k + rank)

        for rank, (point_id, score) in enumerate(sparse_pairs, start=1):
            payload = sparse_payloads.get(point_id)
            if payload is None or not _matches(payload, filters):
                continue
            sparse_rank[point_id] = rank
            sparse_score[point_id] = score
            payloads.setdefault(point_id, payload)
            rrf[point_id] = rrf.get(point_id, 0.0) + 1.0 / (settings.rrf_k + rank)

        fused = sorted(rrf.items(), key=lambda item: item[1], reverse=True)
        debug["fusedCandidates"] = len(fused)
        candidates = fused[: settings.rerank_top_n]

        hits: list[Hit] = []
        for point_id, rrf_score in candidates:
            payload = payloads.get(point_id, {})
            hits.append(
                Hit(
                    id=point_id,
                    score=rrf_score,
                    text=str(payload.get("text", "")),
                    metadata={key: value for key, value in payload.items() if key != "text"},
                    dense_rank=dense_rank.get(point_id),
                    sparse_rank=sparse_rank.get(point_id),
                    rrf_score=rrf_score,
                )
            )

        scores = self.reranker.score(query, [hit.text for hit in hits]) if hits else None
        timings["rerankMs"] = self.reranker.last_latency_ms
        debug["reranked"] = scores is not None
        if scores:
            for hit, score in zip(hits, scores):
                hit.rerank_score = score
                hit.score = score
            hits.sort(key=lambda hit: hit.rerank_score or 0.0, reverse=True)

        selected = _select_context(
            hits, settings.max_chunks_per_source, top_k or settings.final_k
        )
        final = selected[: top_k or settings.final_k]
        debug["finalCount"] = len(final)
        debug["sources"] = sorted({str(hit.metadata.get("source_type", "")) for hit in final})
        debug["timings"] = timings
        return final, debug


def _matches(payload: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    """Client-side equivalent of the Qdrant payload filter (used for BM25 hits)."""
    if not filters:
        return True
    for key, value in filters.items():
        if value in (None, "", [], (), set()):
            continue
        actual = payload.get(key)
        if isinstance(value, list | tuple | set):
            if actual not in value:
                return False
        elif actual != value:
            return False
    return True


def _select_context(hits: list[Hit], cap: int, target: int) -> list[Hit]:
    """Balance the context across sources without leaving budget unused.

    A cap alone can starve the window: six relevant JIRA chunks and a cap of two
    would return two chunks and stop. So the cap is applied first for diversity,
    then the skipped chunks backfill any remaining budget.
    """
    if cap <= 0 or not hits:
        return hits[:target] if target else hits
    counts: dict[str, int] = {}
    selected: list[Hit] = []
    skipped: list[Hit] = []
    for hit in hits:
        source = str(hit.metadata.get("source_type", "unknown"))
        if counts.get(source, 0) >= cap:
            skipped.append(hit)
            continue
        counts[source] = counts.get(source, 0) + 1
        selected.append(hit)
    if target and len(selected) < target:
        selected.extend(skipped[: target - len(selected)])
    return selected
