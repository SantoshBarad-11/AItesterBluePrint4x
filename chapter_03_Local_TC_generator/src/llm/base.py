"""Common LLM interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from models.models import LLMProvider


class LLMError(Exception):
    """User-friendly LLM error."""


class BaseLLM(ABC):
    """Common interface implemented by every LLM provider."""

    provider: LLMProvider
    model: str

    @property
    def name(self) -> str:
        return f"{self.provider.value} ({self.model})"

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the provider can be reached and is usable."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Send a prompt to the model and return the generated text."""
