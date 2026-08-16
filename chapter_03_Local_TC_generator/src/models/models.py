"""Data models for the AI Test Case Generator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class LLMProvider(str, Enum):
    """Supported LLM providers."""

    OLLAMA = "ollama"
    GROQ = "groq"


@dataclass
class JiraIssue:
    """Normalized representation of a Jira issue."""

    key: str
    summary: str
    description: str
    issue_type: str
    priority: str
    status: str
    components: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    url: str = ""


@dataclass
class GenerationResult:
    """Result of a test-case generation run."""

    provider: LLMProvider
    model: str
    content: str
    jira_key: str
    generated_at: datetime


@dataclass
class AppConfig:
    """Application configuration loaded from the .env file."""

    jira_url: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:1b"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    preferred_provider: str = "ollama"
    template_folder: str = "../Templates"
