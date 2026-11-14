"""Helpers shared by every parser."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..normalize import clean_text, guess_updated_at, scrub_pii

# Directories that are pure noise for retrieval and can be huge.
IGNORED_DIRS = {
    ".git", ".idea", ".vscode", "node_modules", "target", "dist", "build",
    "out", "bin", "obj", "__pycache__", ".venv", "venv", ".pytest_cache",
    "playwright-report", "test-results", "allure-results", ".data", "coverage",
}

IGNORED_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    ".ds_store", "thumbs.db",
}

IGNORED_SUFFIXES = {
    ".class", ".jar", ".war", ".zip", ".tar", ".gz", ".exe", ".dll", ".so",
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2",
    ".ttf", ".eot", ".mp4", ".mp3", ".wav", ".pdf.bak", ".lock", ".map",
    ".min.js", ".min.css",
}

TEXT_SUFFIXES = {
    ".md", ".txt", ".csv", ".json", ".xml", ".log", ".vtt", ".srt", ".yaml",
    ".yml", ".properties", ".html", ".htm",
}


def is_ignored(path: Path) -> bool:
    if any(part in IGNORED_DIRS for part in path.parts):
        return True
    if path.name.lower() in IGNORED_FILES:
        return True
    name = path.name.lower()
    return any(name.endswith(suffix) for suffix in IGNORED_SUFFIXES)


def read_text(path: Path) -> str:
    """Read a text file tolerantly; returns "" when the file cannot be decoded."""
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        except OSError:
            return ""
    return ""


def base_metadata(
    *,
    source_type: str,
    source_name: str,
    doc_id: str,
    doc_title: str,
    text: str = "",
    **extra: Any,
) -> dict[str, Any]:
    """The metadata every chunk starts with, before parser-specific extras."""
    metadata: dict[str, Any] = {
        "source_type": source_type,
        "source_name": source_name,
        "doc_id": doc_id,
        "doc_title": doc_title,
        "updated_at": guess_updated_at(text) if text else "",
    }
    metadata.update({key: value for key, value in extra.items() if value not in (None, "")})
    return metadata


def prepare(text: str) -> str:
    """Normalise + redact a block of text in one call."""
    return scrub_pii(clean_text(text))
