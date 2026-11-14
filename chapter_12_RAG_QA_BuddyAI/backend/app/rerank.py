"""Cross-encoder reranking - the single biggest quality lever in the pipeline.

Hybrid retrieval optimises for *recall*: get the right chunk into the top 50.
A cross-encoder then reads the query and each candidate together and optimises
for *precision*: put the best chunk at rank 1. It is ~30x more expensive than a
vector lookup, which is exactly why it runs on 30 candidates and not on 15,000.

If the model cannot be loaded (no disk, no memory, offline), the pipeline keeps
working on RRF order instead of failing the request.
"""

from __future__ import annotations

import threading
import time

from .config import Settings


class Reranker:
    def __init__(self, settings: Settings) -> None:
        self.model_name = settings.reranker_model
        self.enabled = settings.rerank_enabled
        self.device = settings.device
        self.max_chars = max(0, settings.rerank_max_chars)
        self.batch_size = max(1, settings.rerank_batch_size)
        self.torch_threads = settings.torch_threads
        self.last_latency_ms = 0
        self._model = None
        self._failed = False
        self._lock = threading.Lock()

    @property
    def model(self):
        if self._model is None and not self._failed:
            with self._lock:
                if self._model is None and not self._failed:
                    try:
                        import torch

                        if self.torch_threads > 0:
                            torch.set_num_threads(self.torch_threads)

                        from sentence_transformers import CrossEncoder

                        self._model = CrossEncoder(self.model_name, device=self.device)
                    except Exception as error:
                        self._failed = True
                        print(f"! reranker unavailable ({type(error).__name__}: {error}); using RRF order")
        return self._model

    @property
    def status(self) -> str:
        if not self.enabled:
            return "disabled"
        if self._failed:
            return "unavailable"
        return "ready" if self._model is not None else "not-loaded"

    def score(self, query: str, passages: list[str]) -> list[float] | None:
        """Return one relevance score per passage, or ``None`` to fall back.

        Passage length drives cost, so ``RERANK_MAX_CHARS`` can cap what is scored
        - but it is off by default, because truncating a passage throws away the
        part of the evidence the cross-encoder is there to weigh. Shrinking the
        candidate pool is the safer lever for latency.
        """
        if not self.enabled or not passages:
            return None
        model = self.model
        if model is None:
            return None
        started = time.perf_counter()
        try:
            if self.max_chars > 0:
                pairs = [(query, passage[: self.max_chars]) for passage in passages]
            else:
                pairs = [(query, passage) for passage in passages]
            scores = model.predict(pairs, batch_size=self.batch_size, convert_to_numpy=True)
            return [float(value) for value in scores]
        except Exception as error:
            self._failed = True
            print(f"! rerank failed ({type(error).__name__}: {error}); using RRF order")
            return None
        finally:
            self.last_latency_ms = int((time.perf_counter() - started) * 1000)
