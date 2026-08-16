"""Validation helpers."""

from __future__ import annotations

import re

_ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]+-\d+$")
_URL_RE = re.compile(r"^https?://", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_url(value: str) -> bool:
    """Return True if value looks like an http(s) URL."""
    return bool(value.strip()) and bool(_URL_RE.match(value.strip()))


def is_valid_email(value: str) -> bool:
    """Return True if value looks like an email address."""
    return bool(value.strip()) and bool(_EMAIL_RE.match(value.strip()))


def is_valid_jira_key(value: str) -> bool:
    """Return True if value matches a Jira issue key, e.g. PROJ-123."""
    return bool(value.strip()) and bool(_ISSUE_KEY_RE.match(value.strip()))


def extract_jira_key(text: str) -> str | None:
    """Extract the first Jira issue key found in free text.

    Handles lowercase keys (``vwo-49`` -> ``VWO-49``).
    """
    if not text:
        return None
    match = re.search(r"\b[A-Z][A-Z0-9_]+-\d+\b", text.upper())
    return match.group(0) if match else None


def validate_issue_key_or_raise(key: str) -> str:
    """Validate an issue key and return it uppercased, or raise ValueError."""
    key = key.strip().upper()
    if not key:
        raise ValueError("No Jira Issue ID found in your request. Please include an issue key like PROJ-123.")
    if not is_valid_jira_key(key):
        raise ValueError(
            f"'{key}' is not a valid Jira Issue ID. Expected a format like PROJ-123."
        )
    return key
