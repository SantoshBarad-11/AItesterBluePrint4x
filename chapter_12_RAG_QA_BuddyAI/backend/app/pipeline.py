"""Ingestion orchestration: walk -> parse -> embed -> upsert -> remember.

The pipeline is incremental by design. Each file's content hash is stored in
SQLite, so a second run embeds *nothing* that has not changed. That is the whole
mechanism Phase 2's hourly job needs - the scheduler only has to call
``Pipeline.ingest(incremental=True)``.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .config import SETTINGS, Settings
from .embed import Embedder
from .parsers import parse_file
from .parsers.common import is_ignored
from .rerank import Reranker
from .retriever import Retriever
from .schema import Chunk
from .sources import SOURCES, SourceSpec
from .state import State
from .store import VectorStore

ProgressFn = Callable[[str], None]


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        store: VectorStore,
        embedder: Embedder,
        retriever: Retriever,
        state: State,
    ) -> None:
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self.retriever = retriever
        self.state = state

    # ------------------------------------------------------------------ ingest
    def ingest(
        self,
        source_keys: Sequence[str] | None = None,
        *,
        incremental: bool = True,
        recreate: bool = False,
        force: bool = False,
        progress: ProgressFn | None = None,
    ) -> dict:
        say: ProgressFn = progress or (lambda message: None)
        started = time.perf_counter()
        specs = self._select(source_keys)
        if not specs:
            return {"error": "no sources selected", "sources": []}

        run_id = self.state.start_run("incremental" if incremental else "full")
        dimension = self.embedder.dimension
        if not dimension:
            raise RuntimeError(f"could not determine embedding dimension for {self.settings.embedding_model}")
        self.store.ensure_collection(dimension, recreate=recreate and not incremental)

        report: list[dict] = []
        totals = {"files_seen": 0, "files_indexed": 0, "chunks": 0}

        for spec in specs:
            say(f"[{spec.key}] scanning {spec.folder}")
            files = [path for path in walk(spec) if not is_ignored(path.relative_to(spec.path))]
            known = self.state.known_documents(spec.key)
            seen_ids: set[str] = set()

            pending: list[tuple[str, Path, str]] = []
            for path in files:
                doc_id = self._doc_id(spec, path)
                seen_ids.add(doc_id)
                digest = file_hash(path)
                record = known.get(doc_id)
                if (
                    incremental
                    and not force
                    and record
                    and record["content_hash"] == digest
                    and not recreate
                ):
                    continue
                pending.append((doc_id, path, digest))

            stale = [doc_id for doc_id in known if doc_id not in seen_ids]
            if stale:
                self.store.delete_doc_ids(stale)
                self.state.forget_documents(stale)
                say(f"[{spec.key}] removed {len(stale)} deleted document(s)")

            chunks = self._parse_all(spec, pending, say)
            if chunks:
                say(f"[{spec.key}] embedding {len(chunks)} chunk(s)")
                self._write(spec, pending, known, chunks, say)
            else:
                self._write(spec, pending, known, [], say)

            totals["files_seen"] += len(files)
            totals["files_indexed"] += len(pending)
            totals["chunks"] += len(chunks)
            report.append(
                {
                    "source": spec.key,
                    "folder": spec.folder,
                    "files": len(files),
                    "indexed": len(pending),
                    "chunks": len(chunks),
                    "removed": len(stale),
                }
            )
            say(f"[{spec.key}] done - {len(pending)} file(s), {len(chunks)} chunk(s)")

        say("rebuilding lexical (BM25) index")
        bm25_size = self.retriever.refresh_bm25()
        duration_ms = int((time.perf_counter() - started) * 1000)
        self.state.finish_run(
            run_id,
            files_seen=totals["files_seen"],
            files_indexed=totals["files_indexed"],
            chunks=totals["chunks"],
            duration_ms=duration_ms,
            detail=report,
        )
        self.state.clear_cache()
        return {
            "mode": "incremental" if incremental else "full",
            "durationMs": duration_ms,
            "filesSeen": totals["files_seen"],
            "filesIndexed": totals["files_indexed"],
            "chunksIndexed": totals["chunks"],
            "chunkCount": self.store.count,
            "bm25Size": bm25_size,
            "sources": report,
        }

    # ----------------------------------------------------------------- helpers
    def _select(self, source_keys: Sequence[str] | None) -> list[SourceSpec]:
        wanted = {key.lower() for key in source_keys} if source_keys else None
        selected: list[SourceSpec] = []
        for spec in SOURCES:
            if spec.phase != 1 or spec.parser == "skip" or not spec.exists:
                continue
            if wanted and spec.key not in wanted:
                continue
            selected.append(spec)
        return selected

    def _doc_id(self, spec: SourceSpec, path: Path) -> str:
        return f"{spec.folder}/{path.relative_to(spec.path).as_posix()}"

    def _parse_all(
        self, spec: SourceSpec, pending: list[tuple[str, Path, str]], say: ProgressFn
    ) -> list[Chunk]:
        chunks: list[Chunk] = []
        for doc_id, path, _ in pending:
            repo = ""
            if spec.parser == "code":
                relative = path.relative_to(spec.path)
                repo = relative.parts[0] if len(relative.parts) > 1 else spec.folder
            produced = parse_file(
                parser=spec.parser,
                path=path,
                source_type=spec.source_type,
                source_name=spec.folder,
                doc_id=doc_id,
                settings=self.settings,
                repo=repo,
            )
            if produced:
                chunks.extend(produced)
            elif not produced:
                say(f"  - {path.name}: no content extracted")
        return chunks

    def _write(
        self,
        spec: SourceSpec,
        pending: list[tuple[str, Path, str]],
        known: dict[str, Any],
        chunks: list[Chunk],
        say: ProgressFn,
    ) -> None:
        # Embed *before* deleting the previous chunks. Qdrant has no transaction across
        # both halves, so the original order (delete, then embed) left the whole source
        # unsearchable for the entire embedding pass - and permanently if the process
        # died in between. On a slow machine that window is hours.
        vectors: list[list[float]] = []
        if chunks:
            batch = self.settings.embed_batch_size
            for start in range(0, len(chunks), batch):
                window = chunks[start : start + batch]
                vectors.extend(
                    self.embedder.embed_documents(
                        [chunk.text for chunk in window], batch_size=batch
                    )
                )
                # Long ingests must be observable; otherwise a slow run is
                # indistinguishable from a hung one.
                say(f"  embedded {len(vectors)}/{len(chunks)} chunks")

        stale = _owned_ids(known, [doc_id for doc_id, _, _ in pending])
        if stale:
            self.store.delete_doc_ids(stale)
        if chunks:
            self.store.upsert(chunks, vectors)

        by_doc: dict[str, int] = {}
        for chunk in chunks:
            doc_id = str(chunk.metadata.get("doc_id", ""))
            by_doc[doc_id] = by_doc.get(doc_id, 0) + 1

        # Every pending file is recorded, even a file that yielded nothing, so the
        # next incremental run can skip it instead of re-parsing it forever.
        for doc_id, path, digest in pending:
            try:
                stat = path.stat()
            except OSError:
                continue
            self.state.record_document(
                doc_id=doc_id,
                source_key=spec.key,
                source_type=spec.source_type,
                path=str(path),
                content_hash=digest,
                size_bytes=stat.st_size,
                mtime=stat.st_mtime,
                chunk_count=by_doc.get(doc_id, 0),
            )


def _owned_ids(known: dict[str, Any], doc_ids: Sequence[str]) -> list[str]:
    """Every stored id owned by a file: the file itself plus any derived chunks."""
    return [
        known_id
        for known_id in known
        if any(known_id == doc_id or known_id.startswith(f"{doc_id}#") for doc_id in doc_ids)
    ]


def walk(spec: SourceSpec) -> Iterable[Path]:
    """Every candidate file below a source folder, sorted for reproducible runs."""
    if not spec.exists:
        return []
    return sorted(
        (path for path in spec.path.rglob("*") if path.is_file()),
        key=lambda path: path.as_posix().lower(),
    )


def file_hash(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha1()
    try:
        with path.open("rb") as handle:
            while block := handle.read(chunk_size):
                digest.update(block)
    except OSError:
        return ""
    return digest.hexdigest()


def default_pipeline() -> tuple[Pipeline, Retriever]:
    """Build the pipeline used by the CLI (the API builds its own singletons)."""
    settings = SETTINGS
    store = VectorStore(settings)
    embedder = Embedder(settings)
    retriever = Retriever(settings, store, embedder, Reranker(settings))
    pipeline = Pipeline(settings, store, embedder, retriever, State(settings.qdrant_path.parent / "qabuddy.sqlite3"))
    return pipeline, retriever
