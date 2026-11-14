"""Dense embeddings - ``BAAI/bge-m3`` by default.

The model is loaded lazily on first use and cached for the process lifetime:
loading 568M parameters takes seconds, and the API must not pay that cost on the
first question after a restart.
"""

from __future__ import annotations

import threading

from .config import Settings


class Embedder:
    def __init__(self, settings: Settings) -> None:
        self.model_name = settings.embedding_model
        self.device = settings.device
        self._model = None
        self._lock = threading.Lock()

    @property
    def model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    @property
    def dimension(self) -> int:
        model = self.model
        getter = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension", None
        )
        try:
            return int(getter()) if getter else 0
        except Exception:
            return 0

    def embed_documents(self, texts: list[str], batch_size: int = 8, progress: bool = False):
        if not texts:
            return []
        vectors = self.model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=progress,
            convert_to_numpy=True,
        )
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        vectors = self.embed_documents([text])
        return vectors[0] if vectors else []

    @property
    def is_loaded(self) -> bool:
        return self._model is not None
