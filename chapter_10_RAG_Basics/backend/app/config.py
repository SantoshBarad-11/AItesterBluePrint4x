"""Configuration for the RAG backend.

Values come from ``chapter_10_RAG_Basics/docs/.env`` (falling back to
``backend/.env``). Everything has a sane default so the app can boot even when
only the LLM key is present.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
DOCS_DIR = PROJECT_ROOT / "docs"
DATA_DIR = BACKEND_DIR / ".data"

load_dotenv(DOCS_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _int_env(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def find_pdf() -> Path | None:
    """Return the PDF to ingest: ``PDF_PATH`` if set, else the first in ``docs/``."""
    explicit = _env("PDF_PATH")
    if explicit:
        candidate = Path(explicit)
        if not candidate.is_absolute():
            candidate = PROJECT_ROOT / candidate
        if candidate.is_file():
            return candidate
    pdfs = sorted(DOCS_DIR.glob("*.pdf"))
    return pdfs[0] if pdfs else None


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    api_key: str
    base_url: str
    ollama_base_url: str
    ollama_model: str
    top_k: int
    chunk_size: int
    chunk_overlap: int
    embedding_backend: str
    collection_name: str
    pdf_path: Path | None
    host: str
    port: int

    @property
    def pdf_name(self) -> str:
        return self.pdf_path.name if self.pdf_path else "(no PDF found)"

    @property
    def embedding_label(self) -> str:
        if self.embedding_backend.startswith("ollama:"):
            return f"{self.embedding_backend} (local Ollama)"
        return "all-MiniLM-L6-v2 (ONNX, Chroma default)"

    @property
    def llm_ready(self) -> bool:
        if self.provider == "ollama":
            return True
        return bool(self.api_key)

    @classmethod
    def load(cls) -> "Settings":
        provider = _env("LLM_PROVIDER", "deepseek").lower()
        if provider == "openai":
            model = _env("OPENAI_MODEL", "gpt-4o-mini")
            api_key = _env("OPENAI_API_KEY")
            base_url = _env("OPENAI_BASE_URL", "https://api.openai.com/v1")
        elif provider == "ollama":
            model = _env("OLLAMA_MODEL", "gemma3:1b")
            api_key = ""
            base_url = _env("OLLAMA_BASE_URL", "http://localhost:11434")
        else:
            provider = "deepseek"
            model = _env("DEEPSEEK_MODEL", "deepseek-chat")
            api_key = _env("DEEPSEEK_API_KEY")
            base_url = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

        return cls(
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url.rstrip("/"),
            ollama_base_url=_env("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            ollama_model=_env("OLLAMA_MODEL", "gemma3:1b"),
            top_k=max(1, _int_env("TOP_K", 3)),
            chunk_size=max(200, _int_env("CHUNK_SIZE", 800)),
            chunk_overlap=max(0, _int_env("CHUNK_OVERLAP", 120)),
            embedding_backend=_env("EMBEDDING_BACKEND", "chroma-default"),
            collection_name=_env("COLLECTION_NAME", "chapter10_prd"),
            pdf_path=find_pdf(),
            host=_env("HOST", "127.0.0.1"),
            port=_int_env("PORT", 8000),
        )
