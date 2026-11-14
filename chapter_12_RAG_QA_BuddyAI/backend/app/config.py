"""Central configuration for QABuddy.ai.

Every knob is an environment variable with a working default, so the app boots
with nothing but the sample data in ``Data/`` present.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
DATA_DIR = PROJECT_ROOT / "Data"
STATE_DIR = BACKEND_DIR / ".data"

load_dotenv(BACKEND_DIR / ".env")

# Chunk profiles: (target_tokens, overlap_tokens). Sources that are naturally
# atomic (one test-case row, one JIRA ticket, one failure block) ignore these.
CHUNK_PROFILES: dict[str, tuple[int, int]] = {
    "code": (350, 0),
    "docs": (600, 90),
    "pdf": (750, 110),
    "transcript": (500, 80),
    "diagram": (900, 0),
}

# Rough chars-per-token for English prose and code. Used to turn the token
# budgets above into the character windows the chunkers slide over.
CHARS_PER_TOKEN = 4


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- models (the approved stack) ---
    embedding_model: str
    reranker_model: str
    rerank_enabled: bool
    device: str

    # --- vector store ---
    qdrant_mode: str  # "local" (embedded, no Docker) or "server"
    qdrant_url: str
    qdrant_path: Path
    collection: str
    dense_dim: int

    # --- retrieval ---
    dense_top_k: int
    sparse_top_k: int
    rrf_k: int
    rerank_top_n: int
    final_k: int
    max_chunks_per_source: int
    min_score: float
    # A cross-encoder scores query+passage together, so cost scales with passage
    # length and with the size of the pool. The pool is the safe lever; truncating
    # passages is available (RERANK_MAX_CHARS) but off by default because it can
    # reorder results by discarding the evidence the cross-encoder exists to weigh.
    rerank_max_chars: int
    rerank_batch_size: int
    torch_threads: int

    # --- answer generation ---
    provider: str
    model: str
    api_key: str
    base_url: str
    ollama_base_url: str
    ollama_model: str
    temperature: float
    max_tokens: int

    # --- server ---
    host: str
    port: int

    # --- access control ---
    # A shared bearer token. Empty means auth is off, which is only acceptable on
    # localhost: the API holds your company's PRDs, bug history and source code.
    api_token: str

    # --- CORS ---
    # Origins allowed to call /api from a browser. Needed when the UI is served from
    # a different host (e.g. the Vercel deployment) than the API.
    cors_origins: tuple[str, ...]

    # --- phase 2: hourly auto-ingestion ---
    scheduler_enabled: bool
    ingest_interval_minutes: int
    embed_batch_size: int

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_token)

    @property
    def llm_ready(self) -> bool:
        if self.provider == "ollama":
            return True
        return bool(self.api_key)

    @property
    def llm_label(self) -> str:
        if self.provider == "ollama":
            return f"{self.ollama_model} (local Ollama)"
        return f"{self.model} ({self.provider}{'' if self.api_key else ', no key'})"

    def chunk_window(self, profile: str) -> tuple[int, int]:
        """Return (size_chars, overlap_chars) for a chunk profile name."""
        tokens, overlap = CHUNK_PROFILES.get(profile, CHUNK_PROFILES["docs"])
        return tokens * CHARS_PER_TOKEN, overlap * CHARS_PER_TOKEN

    @classmethod
    def load(cls) -> "Settings":
        provider = _env("LLM_PROVIDER", "deepseek").lower()
        if provider == "openai":
            model = _env("OPENAI_MODEL", "gpt-4o-mini")
            api_key = _env("OPENAI_API_KEY")
            base_url = _env("OPENAI_BASE_URL", "https://api.openai.com/v1")
        elif provider == "ollama":
            model = _env("OLLAMA_MODEL", "qwen3:8b")
            api_key = ""
            base_url = _env("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/") + "/v1"
        else:
            provider = "deepseek"
            model = _env("DEEPSEEK_MODEL", "deepseek-chat")
            api_key = _env("DEEPSEEK_API_KEY")
            base_url = _env("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")

        mode = _env("QDRANT_MODE", "local").lower()
        qdrant_path = Path(_env("QDRANT_PATH", str(STATE_DIR / "qdrant")))
        if not qdrant_path.is_absolute():
            qdrant_path = BACKEND_DIR / qdrant_path

        return cls(
            embedding_model=_env("EMBEDDING_MODEL", "BAAI/bge-m3"),
            reranker_model=_env("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"),
            rerank_enabled=_bool("RERANK_ENABLED", True),
            device=_env("DEVICE", "cpu"),
            qdrant_mode=mode if mode in {"local", "server"} else "local",
            qdrant_url=_env("QDRANT_URL", "http://127.0.0.1:6333"),
            qdrant_path=qdrant_path,
            collection=_env("COLLECTION_NAME", "qabuddy"),
            dense_dim=_int("DENSE_DIM", 1024),
            dense_top_k=_int("DENSE_TOP_K", 50),
            sparse_top_k=_int("SPARSE_TOP_K", 50),
            rrf_k=_int("RRF_K", 60),
            rerank_top_n=_int("RERANK_TOP_N", 30),
            final_k=_int("FINAL_K", 6),
            max_chunks_per_source=_int("MAX_CHUNKS_PER_SOURCE", 2),
            min_score=_float("MIN_SCORE", 0.0),
            rerank_max_chars=_int("RERANK_MAX_CHARS", 0),
            rerank_batch_size=_int("RERANK_BATCH_SIZE", 8),
            torch_threads=_int("TORCH_THREADS", 0),
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url.rstrip("/"),
            ollama_base_url=_env("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            ollama_model=_env("OLLAMA_MODEL", "qwen3:8b"),
            temperature=_float("TEMPERATURE", 0.1),
            max_tokens=_int("MAX_TOKENS", 1200),
            host=_env("HOST", "127.0.0.1"),
            port=_int("PORT", 8012),
            api_token=_env("QABUDDY_API_TOKEN", ""),
            cors_origins=tuple(
                origin.strip()
                for origin in _env(
                    "CORS_ORIGINS", "http://127.0.0.1:5175,http://localhost:5175"
                ).split(",")
                if origin.strip()
            ),
            scheduler_enabled=_bool("SCHEDULER_ENABLED", True),
            ingest_interval_minutes=max(1, _int("INGEST_INTERVAL_MINUTES", 60)),
            embed_batch_size=max(1, _int("EMBED_BATCH_SIZE", 8)),
        )


SETTINGS = Settings.load()
