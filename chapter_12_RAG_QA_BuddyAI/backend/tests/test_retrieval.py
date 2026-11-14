"""Hybrid retrieval: fusion, filtering and context selection.

These run against fakes rather than the real models, so they are fast and hermetic
while still covering the logic that decides which six chunks reach the generator.
"""

from __future__ import annotations

from typing import Any

from app.config import SETTINGS
from app.retriever import Retriever, _matches, _select_context
from app.schema import Hit


def hit(identifier: str, source_type: str, rank: int = 1) -> Hit:
    return Hit(
        id=identifier,
        score=1.0 / rank,
        text=f"text for {identifier}",
        metadata={"source_type": source_type, "doc_id": identifier},
    )


class FakeStore:
    """Returns canned dense results and payloads by id."""

    def __init__(self, dense: list[tuple[str, float, dict[str, Any]]]) -> None:
        self.dense = dense

    def search(self, vector, top_k, query_filter=None):
        return self.dense[:top_k]

    def fetch(self, ids):
        wanted = set(ids)
        return {
            identifier: {"text": f"text for {identifier}", **payload}
            for identifier, _, payload in self.dense
            if identifier in wanted
        }


class FakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return [0.0, 0.0]


class OffReranker:
    enabled = False
    last_latency_ms = 0

    def score(self, query, passages):
        return None

    @property
    def status(self) -> str:
        return "disabled"


def build_retriever(corpus: list[tuple[str, dict[str, Any]]]) -> Retriever:
    dense = [(identifier, 1.0 / (position + 1), payload) for position, (identifier, payload) in enumerate(corpus)]
    store = FakeStore(dense)
    retriever = Retriever(SETTINGS, store, FakeEmbedder(), OffReranker())  # type: ignore[arg-type]
    ids = [identifier for identifier, _ in corpus]
    texts = [payload.get("text", "") for _, payload in corpus]
    retriever.bm25.index(ids, texts)
    return retriever


# --------------------------------------------------------------------- fusion
def test_a_chunk_ranked_first_by_both_arms_wins():
    corpus = [
        ("a", {"text": "flaky testLoginPositiveVWO retry waitJVM", "source_type": "jira_ticket"}),
        ("b", {"text": "checkout cart parallel sessions", "source_type": "test_case"}),
        ("c", {"text": "heatmap renders for a running experiment", "source_type": "test_case"}),
    ]
    retriever = build_retriever(corpus)
    hits, debug = retriever.search("testLoginPositiveVWO flaky", top_k=2)

    assert hits[0].id == "a"
    assert hits[0].dense_rank == 1 and hits[0].sparse_rank == 1
    assert hits[0].rrf_score > hits[1].rrf_score
    assert debug["denseCandidates"] == 3
    assert debug["reranked"] is False
    assert "denseMs" in debug["timings"] and "rerankMs" in debug["timings"]


def test_query_expansion_is_reported_and_used():
    corpus = [("a", {"text": "test case for login", "source_type": "test_case"})]
    retriever = build_retriever(corpus)
    _, debug = retriever.search("how many TC exist", top_k=1)
    assert debug["expandedQuery"] != debug["query"]
    assert "test case" in debug["expandedQuery"]


def test_filters_exclude_lexically_matched_chunks():
    corpus = [
        ("a", {"text": "login test case details", "source_type": "test_case"}),
        ("b", {"text": "login test case discussed in standup", "source_type": "meeting_note"}),
    ]
    retriever = build_retriever(corpus)
    hits, _ = retriever.search("login test case", top_k=5, filters={"source_type": ["test_case"]})
    assert [h.id for h in hits] == ["a"]


# ------------------------------------------------------------- _matches helper
def test_matches_supports_scalars_lists_and_empty_values():
    payload = {"source_type": "code", "repo": "selenium"}
    assert _matches(payload, None) is True
    assert _matches(payload, {}) is True
    assert _matches(payload, {"source_type": "code"}) is True
    assert _matches(payload, {"source_type": ["jira_ticket", "code"]}) is True
    assert _matches(payload, {"source_type": "prd"}) is False
    assert _matches(payload, {"missing": "x"}) is False
    assert _matches(payload, {"repo": ""}) is True


# ---------------------------------------------------------- context selection
def test_source_cap_keeps_the_context_balanced():
    hits = [hit("j1", "jira_ticket"), hit("j2", "jira_ticket"), hit("j3", "jira_ticket"), hit("c1", "code")]
    selected = _select_context(hits, cap=2, target=4)
    assert [h.id for h in selected] == ["j1", "j2", "c1", "j3"]


def test_source_cap_backfills_rather_than_leaving_budget_unused():
    # Six relevant JIRA chunks with a cap of two must still fill a four-slot window.
    hits = [hit(f"j{index}", "jira_ticket") for index in range(6)]
    assert len(_select_context(hits, cap=2, target=4)) == 4


def test_zero_cap_disables_the_balance():
    hits = [hit("j1", "jira_ticket"), hit("j2", "jira_ticket"), hit("j3", "jira_ticket")]
    assert len(_select_context(hits, cap=0, target=2)) == 2


def test_empty_hits_are_handled():
    assert _select_context([], cap=2, target=6) == []


def test_search_on_an_empty_index_returns_nothing():
    retriever = build_retriever([])
    hits, debug = retriever.search("anything", top_k=3)
    assert hits == []
    assert debug["finalCount"] == 0
