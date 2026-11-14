"""Export the chunked PRD as a static corpus for the browser-side RAG app.

The Vercel deployment cannot run this FastAPI backend (no persistent disk, and
the ChromaDB/onnxruntime bundle exceeds the serverless size limit), so chunking
happens here at build time and the result is written to
``frontend/public/corpus.json``.

Usage::

    cd chapter_10_RAG_Basics\\backend
    .\\.venv\\Scripts\\python.exe export_corpus.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app import chunking
from app.config import PROJECT_ROOT, Settings

OUTPUT = PROJECT_ROOT / "frontend" / "public" / "corpus.json"
EMBEDDING_MODEL = "Xenova/all-MiniLM-L6-v2"


def main() -> int:
    settings = Settings.load()
    if settings.pdf_path is None or not settings.pdf_path.is_file():
        print(f"error: no PDF found (looked for PDF_PATH and {settings.pdf_path})", file=sys.stderr)
        return 1

    pages = chunking.extract_pages(settings.pdf_path)
    chunks = chunking.build_chunks(pages, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        print("error: no text could be extracted from the PDF", file=sys.stderr)
        return 1

    corpus = {
        "source": settings.pdf_name,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "embeddingModel": EMBEDDING_MODEL,
        "chunkSize": settings.chunk_size,
        "chunkOverlap": settings.chunk_overlap,
        "pageCount": len(pages),
        "stats": {
            "documentChars": sum(len(page.text) for page in pages),
            "chunkCount": len(chunks),
            "avgChunkChars": round(sum(chunk.chars for chunk in chunks) / len(chunks), 1),
        },
        "chunks": [
            {
                "id": f"chunk-{chunk.index:04d}",
                "index": chunk.index,
                "page": chunk.page,
                "chars": chunk.chars,
                "text": chunk.text,
                "preview": chunk.preview(),
            }
            for chunk in chunks
        ],
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(corpus, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"wrote {OUTPUT} - {len(chunks)} chunks from {len(pages)} pages "
        f"({corpus['stats']['documentChars']} chars)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
