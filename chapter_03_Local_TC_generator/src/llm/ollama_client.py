"""Ollama local LLM client."""

from __future__ import annotations

import requests

from llm.base import BaseLLM, LLMError
from models.models import LLMProvider
from utils.logger import get_logger

logger = get_logger("ollama")

_TIMEOUT_SECONDS = 120


class OllamaClient(BaseLLM):
    """Client for a locally hosted Ollama instance."""

    provider = LLMProvider.OLLAMA

    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def is_available(self) -> bool:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=10)
            return response.status_code == 200
        except requests.exceptions.RequestException:
            return False

    def generate(self, prompt: str) -> str:
        logger.info("Calling Ollama model %s at %s", self.model, self.base_url)
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
                timeout=_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            data = response.json()
            content = (data.get("response") or "").strip()
            if not content:
                raise LLMError("Ollama returned an empty response.")
            return content
        except LLMError:
            raise
        except requests.exceptions.RequestException as exc:
            logger.error("Ollama request failed: %s", type(exc).__name__)
            raise LLMError(
                "Ollama is unavailable.\n"
                "Verify that Ollama is running, or select Groq as the LLM provider."
            ) from None
