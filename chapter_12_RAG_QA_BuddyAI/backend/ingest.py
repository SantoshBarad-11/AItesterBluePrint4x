"""Ingestion CLI.

    python ingest.py                      # incremental, every Phase 1 source
    python ingest.py --recreate           # wipe the collection and rebuild
    python ingest.py --sources jira logs  # a subset
    python ingest.py --list               # show the source registry
"""

from __future__ import annotations

import argparse
import sys

from app.config import SETTINGS
from app.pipeline import default_pipeline
from app.sources import SOURCES, source_summary


def main() -> int:
    parser = argparse.ArgumentParser(description="QABuddy.ai ingestion")
    parser.add_argument("--sources", nargs="*", help="source keys (default: all Phase 1 sources)")
    parser.add_argument("--recreate", action="store_true", help="delete the collection and re-embed everything")
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-embed the selected sources even when the files themselves are unchanged",
    )
    parser.add_argument("--list", action="store_true", help="print the source registry and exit")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if args.list:
        for entry in source_summary():
            status = "present" if entry["exists"] else "MISSING"
            phase = "P2" if entry["phase"] == 2 else "P1"
            print(f"{entry['key']:<14} {phase} {status:<8} {entry['folder']:<28} -> {entry['parser']}")
        return 0

    unknown = [key for key in (args.sources or []) if key not in {spec.key for spec in SOURCES}]
    if unknown:
        print(f"unknown source key(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    print(f"embedding model : {SETTINGS.embedding_model}")
    print(f"reranker        : {SETTINGS.reranker_model} ({'on' if SETTINGS.rerank_enabled else 'off'})")
    print(f"vector store    : Qdrant ({SETTINGS.qdrant_mode}) collection={SETTINGS.collection}")
    print()

    pipeline, _ = default_pipeline()
    report = pipeline.ingest(
        args.sources,
        incremental=not args.recreate,
        recreate=args.recreate,
        force=args.force,
        progress=(lambda message: None) if args.quiet else (lambda message: print(f"  {message}")),
    )

    print()
    print(f"files seen     : {report.get('filesSeen')}")
    print(f"files indexed  : {report.get('filesIndexed')}")
    print(f"chunks indexed : {report.get('chunksIndexed')}")
    print(f"chunks total   : {report.get('chunkCount')}")
    print(f"bm25 documents : {report.get('bm25Size')}")
    print(f"duration       : {report.get('durationMs')} ms")
    for entry in report.get("sources", []):
        print(f"  - {entry['source']:<14} files={entry['files']:<5} indexed={entry['indexed']:<5} chunks={entry['chunks']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
