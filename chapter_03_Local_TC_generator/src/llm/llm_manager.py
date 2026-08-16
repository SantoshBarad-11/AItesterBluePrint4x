"""LLM provider selection and fallback logic."""

from __future__ import annotations

from datetime import datetime

from llm.base import BaseLLM, LLMError
from llm.groq_client import GroqClient
from llm.ollama_client import OllamaClient
from models.models import AppConfig, GenerationResult, LLMProvider
from utils.logger import get_logger

logger = get_logger("llm_manager")


class LLMManager:
    """Selects and uses an LLM provider with fallback."""

    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self._ollama: OllamaClient | None = None
        self._groq: GroqClient | None = None

    def _get_ollama(self) -> OllamaClient:
        if self._ollama is None:
            self._ollama = OllamaClient(self.cfg.ollama_base_url, self.cfg.ollama_model)
        return self._ollama

    def _get_groq(self) -> GroqClient:
        if self._groq is None:
            self._groq = GroqClient(self.cfg.groq_api_key, self.cfg.groq_model)
        return self._groq

    def _build_result(self, client: BaseLLM, content: str, jira_key: str) -> GenerationResult:
        return GenerationResult(
            provider=client.provider,
            model=client.model,
            content=content,
            jira_key=jira_key,
            generated_at=datetime.now(),
        )

    def generate(self, prompt: str, jira_key: str, preferred: str | None = None) -> GenerationResult:
        """Generate a response using the requested provider or auto-fallback.

        Selection logic:
          * ``preferred`` explicitly set (ollama/groq) -> use it or fail clearly.
          * otherwise use cfg.preferred_provider; on failure fall back to Groq
            when configured, else raise a friendly error.
        """
        choice = (preferred or self.cfg.preferred_provider or LLMProvider.OLLAMA.value).lower()

        if choice == LLMProvider.OLLAMA.value:
            return self._generate_ollama(prompt, jira_key, prefer=True)
        if choice == LLMProvider.GROQ.value:
            return self._generate_groq(prompt, jira_key)

        raise LLMError(f"Unknown LLM provider '{choice}'.")

    def _generate_ollama(self, prompt: str, jira_key: str, prefer: bool) -> GenerationResult:
        ollama = self._get_ollama()
        if not ollama.is_available():
            logger.info("Ollama unavailable; %s", "falling back to Groq" if prefer else "aborting")
            if prefer:
                return self._generate_groq(prompt, jira_key)
            raise LLMError(
                "Ollama is unavailable.\n"
                "Verify that Ollama is running, or select Groq as the LLM provider."
            )
        try:
            content = ollama.generate(prompt)
        except LLMError as exc:
            if prefer:
                logger.info("Ollama failed; falling back to Groq: %s", exc)
                return self._generate_groq(prompt, jira_key)
            raise
        return self._build_result(ollama, content, jira_key)

    def _generate_groq(self, prompt: str, jira_key: str) -> GenerationResult:
        groq = self._get_groq()
        if not groq.api_key:
            raise LLMError(
                "No LLM provider is available.\n"
                "Verify that Ollama is running, or add a Groq API Key in Settings."
            )
        if not groq.is_available():
            raise LLMError(
                "Groq is unavailable.\n"
                "Verify the Groq API Key in Settings, or start Ollama."
            )
        content = groq.generate(prompt)
        return self._build_result(groq, content, jira_key)
