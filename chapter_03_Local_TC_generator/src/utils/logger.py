"""Logging setup with secret redaction."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

_SENSITIVE_ENV_KEYS = ("JIRA_API_TOKEN", "GROQ_API_KEY", "JIRA_EMAIL")
_redacted_values: list[str] = []


def _collect_secrets() -> list[str]:
    secrets = []
    for key in _SENSITIVE_ENV_KEYS:
        value = os.environ.get(key, "")
        if value.strip():
            secrets.append(value)
    # Jira API tokens are basic-auth pairs "email:token" — never let either half leak.
    email = os.environ.get("JIRA_EMAIL", "")
    token = os.environ.get("JIRA_API_TOKEN", "")
    if email.strip() and token.strip():
        secrets.append(f"{email}:{token}")
    return secrets


class RedactingFilter(logging.Filter):
    """Scrub known secret values from every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        scrubbed = message
        for secret in _redacted_values:
            if secret and secret in scrubbed:
                scrubbed = scrubbed.replace(secret, "[REDACTED]")
        if scrubbed != message:
            record.msg = scrubbed
            record.args = ()
        return True


_loggers: dict[str, logging.Logger] = {}


def get_logger(name: str) -> logging.Logger:
    """Return a module logger with console + rotating file handlers."""
    if name in _loggers:
        return _loggers[name]

    logger = logging.getLogger(f"tcgen.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not _redacted_values:
        _redacted_values.extend(_collect_secrets())

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    logs_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    os.makedirs(logs_dir, exist_ok=True)
    file_handler = RotatingFileHandler(
        os.path.join(logs_dir, "app.log"),
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    redacting = RedactingFilter()
    logger.addFilter(redacting)

    _loggers[name] = logger
    return logger
