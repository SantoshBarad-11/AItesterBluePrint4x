"""SQLite state: the ingestion registry, run history, query log and answer cache.

This is what turns "re-ingest everything every time" into an incremental job:
``documents`` remembers the content hash and mtime of every file that was
indexed, so a Phase 2 hourly run only re-embeds what actually changed.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id       TEXT PRIMARY KEY,
    source_key   TEXT NOT NULL,
    source_type  TEXT NOT NULL,
    path         TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL,
    mtime        REAL NOT NULL,
    chunk_count  INTEGER NOT NULL,
    indexed_at   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ingest_runs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at   REAL NOT NULL,
    finished_at  REAL,
    mode         TEXT NOT NULL,
    files_seen   INTEGER DEFAULT 0,
    files_indexed INTEGER DEFAULT 0,
    chunks       INTEGER DEFAULT 0,
    duration_ms  INTEGER,
    detail       TEXT
);
CREATE TABLE IF NOT EXISTS query_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    asked_at    REAL NOT NULL,
    question    TEXT NOT NULL,
    answer      TEXT,
    hit_count   INTEGER,
    latency_ms  INTEGER,
    filters     TEXT
);
CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key  TEXT PRIMARY KEY,
    question   TEXT NOT NULL,
    payload    TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class State:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.executescript(SCHEMA)
            self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    # ------------------------------------------------------------- documents
    def known_documents(self, source_key: str | None = None) -> dict[str, sqlite3.Row]:
        query = "SELECT * FROM documents"
        params: tuple[Any, ...] = ()
        if source_key:
            query += " WHERE source_key = ?"
            params = (source_key,)
        with self._lock:
            rows = self._connection.execute(query, params).fetchall()
        return {row["doc_id"]: row for row in rows}

    def record_document(
        self,
        *,
        doc_id: str,
        source_key: str,
        source_type: str,
        path: str,
        content_hash: str,
        size_bytes: int,
        mtime: float,
        chunk_count: int,
    ) -> None:
        with self._lock:
            self._connection.execute(
                """
                INSERT INTO documents (doc_id, source_key, source_type, path, content_hash,
                                       size_bytes, mtime, chunk_count, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(doc_id) DO UPDATE SET
                    content_hash=excluded.content_hash,
                    size_bytes=excluded.size_bytes,
                    mtime=excluded.mtime,
                    chunk_count=excluded.chunk_count,
                    indexed_at=excluded.indexed_at
                """,
                (doc_id, source_key, source_type, path, content_hash, size_bytes, mtime, chunk_count, time.time()),
            )
            self._connection.commit()

    def forget_documents(self, doc_ids: list[str]) -> None:
        if not doc_ids:
            return
        with self._lock:
            self._connection.executemany("DELETE FROM documents WHERE doc_id = ?", [(doc_id,) for doc_id in doc_ids])
            self._connection.commit()

    # ------------------------------------------------------------ ingest runs
    def start_run(self, mode: str) -> int:
        with self._lock:
            cursor = self._connection.execute(
                "INSERT INTO ingest_runs (started_at, mode) VALUES (?, ?)", (time.time(), mode)
            )
            self._connection.commit()
            return int(cursor.lastrowid or 0)

    def finish_run(self, run_id: int, **stats: Any) -> None:
        detail = stats.pop("detail", None)
        with self._lock:
            self._connection.execute(
                """
                UPDATE ingest_runs
                   SET finished_at = ?, files_seen = ?, files_indexed = ?,
                       chunks = ?, duration_ms = ?, detail = ?
                 WHERE id = ?
                """,
                (
                    time.time(),
                    stats.get("files_seen", 0),
                    stats.get("files_indexed", 0),
                    stats.get("chunks", 0),
                    stats.get("duration_ms", 0),
                    json.dumps(detail) if detail is not None else None,
                    run_id,
                ),
            )
            self._connection.commit()

    def last_runs(self, limit: int = 5) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM ingest_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------------------------------------------------------------- queries
    def log_query(self, question: str, answer: str, hit_count: int, latency_ms: int, filters: Any) -> None:
        with self._lock:
            self._connection.execute(
                "INSERT INTO query_log (asked_at, question, answer, hit_count, latency_ms, filters) VALUES (?, ?, ?, ?, ?, ?)",
                (time.time(), question, answer, hit_count, latency_ms, json.dumps(filters or {})),
            )
            self._connection.commit()

    def recent_queries(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT asked_at, question, hit_count, latency_ms FROM query_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    # ----------------------------------------------------------- answer cache
    def get_cached_answer(self, cache_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT payload FROM answer_cache WHERE cache_key = ?", (cache_key,)
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def cache_answer(self, cache_key: str, question: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._connection.execute(
                "INSERT OR REPLACE INTO answer_cache (cache_key, question, payload, created_at) VALUES (?, ?, ?, ?)",
                (cache_key, question, json.dumps(payload), time.time()),
            )
            self._connection.commit()

    def clear_cache(self) -> None:
        with self._lock:
            self._connection.execute("DELETE FROM answer_cache")
            self._connection.commit()
