"""Groq cloud LLM client."""

from __future__ import annotations

import requests

from llm.base import BaseLLM, LLMError
from models.models import LLMProvider
from utils.logger import get_logger

logger = get_logger("groq")

_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
_TIMEOUT_SECONDS = 60


class GroqClient(BaseLLM):
    """Client for the Groq API (OpenAI-compatible chat completions)."""

    provider = LLMProvider.GROQ

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def is_available(self) -> bool:
        if not self.api_key:
            return False
        try:
            response = requests.get(
                f"{_GROQ_BASE_URL}/models",
                headers=self._headers(),
                timeout=10,
            )
            return response.status_code == 200
        except requests.exceptions.RequestException:
            return False

    def generate(self, prompt: str) -> str:
        logger.info("Calling Groq model %s", self.model)
        try:
            response = requests.post(
                f"{_GROQ_BASE_URL}/chat/completions",
                headers=self._headers(),
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                },
                timeout=_TIMEOUT_SECONDS,
            )
            if response.status_code == 401:
                raise LLMError(
                    "Groq authentication failed.\n"
                    "Please verify the Groq API Key in Settings."
                )
            response.raise_for_status()
            data = response.json()
            content = (
                data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            )
            if not content:
                raise LLMError("Groq returned an empty response.")
            return content
        except LLMError:
            raise
        except requests.exceptions.RequestException as exc:
            logger.error("Groq request failed: %s", type(exc).__name__)
            raise LLMError(
                "Unable to reach the Groq API. Please check your network connection."
            ) from None
