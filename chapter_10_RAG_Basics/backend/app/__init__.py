"""Chapter 10 RAG Basics — a small, inspectable retrieval-augmented generation backend.

Modules
-------
config    : settings loaded from ``docs/.env``.
chunking  : PDF text extraction + overlapping window chunking.
store     : ChromaDB persistent vector store with a readable scoring layer.
llm       : DeepSeek (OpenAI-compatible) client with a local Ollama fallback.
main      : FastAPI application exposing the `/api/*` surface.
"""

__all__ = ["chunking", "config", "llm", "store"]
