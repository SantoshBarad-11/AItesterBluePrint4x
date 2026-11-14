"""The one data contract every parser produces and every retriever consumes.

A ``Chunk`` is deliberately flat: ``text`` is what gets embedded, and
``metadata`` is what gets filtered on, cited from, and rendered in the UI.
Keeping metadata flat (no nested dicts) is what lets Qdrant filter on any field
without payload indexing gymnastics.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

# Metadata keys the UI and the answer layer rely on. Parsers may add more.
CORE_KEYS = (
    "source_type",
    "source_name",
    "doc_id",
    "doc_title",
    "chunk_index",
    "content_hash",
    "char_count",
    "token_estimate",
    "updated_at",
)


def _flatten(value: Any) -> Any:
    """Coerce values to the scalar types Qdrant accepts in a payload."""
    if value is None:
        return ""
    if isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, list | tuple | set):
        return [str(item) for item in value]
    return str(value)


@dataclass
class Chunk:
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.text = self.text.strip()
        self.metadata = {key: _flatten(value) for key, value in self.metadata.items()}
        self.metadata.setdefault("char_count", len(self.text))
        self.metadata.setdefault("token_estimate", max(1, len(self.text) // 4))
        self.metadata.setdefault("content_hash", content_hash(self.text))

    @property
    def id(self) -> str:
        """Deterministic point id: re-ingesting the same text updates, never duplicates.

        Qdrant only accepts unsigned integers or UUIDs as point ids, so the hash is
        formatted as a UUID rather than shipped as raw hex.
        """
        key = "|".join(
            str(self.metadata.get(field, ""))
            for field in ("source_type", "doc_id", "chunk_index", "content_hash")
        )
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return f"{digest[0:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"

    def payload(self) -> dict[str, Any]:
        return {**self.metadata, "text": self.text}

    def citation(self, label: str = "") -> str:
        """Human-readable source reference shown next to a claim."""
        meta = self.metadata
        parts: list[str] = []
        if meta.get("ticket_key"):
            parts.append(str(meta["ticket_key"]))
        if meta.get("test_case_id"):
            parts.append(f"TC {meta['test_case_id']}")
        if meta.get("symbol"):
            parts.append(str(meta["symbol"]))
        parts.append(str(meta.get("doc_id") or meta.get("doc_title") or "unknown"))
        if meta.get("section"):
            parts.append(f"section: {meta['section']}")
        if meta.get("page"):
            parts.append(f"p{meta['page']}")
        if meta.get("build_id"):
            parts.append(f"build #{meta['build_id']}")
        head = f"{label} " if label else ""
        return head + " | ".join(parts)


def content_hash(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()


@dataclass
class Hit:
    """A retrieved chunk plus the evidence of *why* it was retrieved."""

    id: str
    score: float
    text: str
    metadata: dict[str, Any]
    dense_rank: int | None = None
    sparse_rank: int | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None

    def preview(self, limit: int = 320) -> str:
        flat = " ".join(self.text.split())
        return flat if len(flat) <= limit else flat[: limit - 3].rstrip() + "..."

    def to_dict(self, preview_limit: int = 320) -> dict[str, Any]:
        return {
            "id": self.id,
            "score": round(self.score, 4),
            "denseRank": self.dense_rank,
            "sparseRank": self.sparse_rank,
            "rrfScore": round(self.rrf_score, 6),
            "rerankScore": None if self.rerank_score is None else round(self.rerank_score, 4),
            "preview": self.preview(preview_limit),
            "text": self.text,
            "metadata": self.metadata,
        }


@dataclass
class Citation:
    label: str
    source_type: str
    doc_id: str
    reference: str
    snippet: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "sourceType": self.source_type,
            "docId": self.doc_id,
            "reference": self.reference,
            "snippet": self.snippet,
            "metadata": self.metadata,
        }
