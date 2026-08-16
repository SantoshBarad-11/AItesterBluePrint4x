"""Configuration management backed by a local .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv, set_key

from models.models import AppConfig
from utils.validators import is_valid_email, is_valid_url

ENV_FILE_NAME = ".env"
_DEFAULT_TEMPLATE_FOLDER = "../Templates"


def _env_path() -> Path:
    """Absolute path to the .env file (src/.env)."""
    return Path(__file__).resolve().parent.parent / ENV_FILE_NAME


def load_env() -> AppConfig:
    """Load configuration from the .env file (if present) plus environment."""
    env_path = _env_path()
    if env_path.exists():
        load_dotenv(env_path, override=False)

    values = dotenv_values(env_path) if env_path.exists() else {}

    def get(key: str, default: str = "") -> str:
        return os.environ.get(key) or values.get(key) or default

    return AppConfig(
        jira_url=get("JIRA_URL"),
        jira_email=get("JIRA_EMAIL"),
        jira_api_token=get("JIRA_API_TOKEN"),
        ollama_base_url=get("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=get("OLLAMA_MODEL", "gemma3:1b"),
        groq_api_key=get("GROQ_API_KEY"),
        groq_model=get("GROQ_MODEL", "llama-3.3-70b-versatile"),
        preferred_provider=get("PREFERRED_PROVIDER", "ollama"),
        template_folder=get("TEMPLATE_FOLDER", _DEFAULT_TEMPLATE_FOLDER),
    )


_ENV_KEY_MAP = {
    "jira_url": "JIRA_URL",
    "jira_email": "JIRA_EMAIL",
    "jira_api_token": "JIRA_API_TOKEN",
    "ollama_base_url": "OLLAMA_BASE_URL",
    "ollama_model": "OLLAMA_MODEL",
    "groq_api_key": "GROQ_API_KEY",
    "groq_model": "GROQ_MODEL",
    "preferred_provider": "PREFERRED_PROVIDER",
    "template_folder": "TEMPLATE_FOLDER",
}


def save_env(updates: dict) -> Path:
    """Write non-empty values to the .env file, preserving existing keys.

    Returns the path written. Values with empty strings are skipped so a
    blank field never wipes a stored secret.
    """
    env_path = _env_path()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    if not env_path.exists():
        env_path.touch()

    for attr, value in updates.items():
        if value is None:
            continue
        value = str(value).strip()
        if not value:
            continue
        key = _ENV_KEY_MAP.get(attr)
        if key:
            set_key(str(env_path), key, value)

    return env_path


def mask(secret: str) -> str:
    """Return a masked display value for a secret."""
    return "••••••••" if secret else ""


def validate_config(cfg: AppConfig) -> list[str]:
    """Return a list of user-friendly configuration problems (empty if OK)."""
    problems: list[str] = []

    if not cfg.jira_url:
        problems.append("Jira URL is not set.")
    elif not is_valid_url(cfg.jira_url):
        problems.append("Jira URL must start with http:// or https://.")

    if not cfg.jira_email:
        problems.append("Jira Email is not set.")
    elif not is_valid_email(cfg.jira_email):
        problems.append("Jira Email does not look like a valid email address.")

    if not cfg.jira_api_token:
        problems.append("Jira API Token is not set.")

    if not cfg.ollama_base_url:
        problems.append("Ollama Base URL is not set.")
    elif not is_valid_url(cfg.ollama_base_url):
        problems.append("Ollama Base URL must start with http:// or https://.")

    if not cfg.ollama_model:
        problems.append("Ollama Model is not set.")

    return problems
