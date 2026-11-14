"""Text normalisation applied to *everything* before it is embedded or indexed.

Three jobs live here:

1. **Cleanup** - make chunk sizes comparable and strip artifacts that survive
   PDF extraction, VTT files and CI logs (ANSI colour codes, page footers,
   soft hyphens, non-breaking spaces).
2. **Redaction** - credentials and personal data must never reach the vector DB.
3. **Terminology** - QA teams do not phrase questions the way documents phrase
   answers. The glossary bridges "TC", "test case" and "testcase" both at index
   time and at query time.
"""

from __future__ import annotations

import re
import unicodedata

_SPACES = re.compile(r"[ \t\u00a0\u2007\u202f]+")
_BLANK_LINES = re.compile(r"\n{3,}")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_LOG_TIMESTAMP = re.compile(r"^\[\d{4}-\d{2}-\d{2}T[\d:.]+Z\]\s?")
_BRACKET_TIMESTAMP = re.compile(r"^\[\d{4}-\d{2}-\d{2}[ T][\d:]+[^\]]*\]\s?")
_PAGE_NUMBER = re.compile(r"^\s*(page\s+)?\d{1,4}(\s*(of|/)\s*\d{1,4})?\s*$", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_SECRET = re.compile(
    r"(?i)\b(pass(?:word|wd)?|secret|api[_-]?key|token|bearer)\b\s*[:=]\s*(\"[^\"]*\"|'[^']*'|\S+)"
)

# Bidirectional QA-domain glossary. Keys are canonical, values are the spellings
# that must retrieve the same chunks.
GLOSSARY: dict[str, tuple[str, ...]] = {
    "test case": ("tc", "testcase", "test cases", "testcases", "test script"),
    "rtm": ("requirements traceability matrix", "traceability matrix", "coverage matrix"),
    "rca": ("root cause analysis", "root-cause"),
    "pom": ("page object model", "pageobject", "page objects"),
    "prd": ("product requirements document", "product requirement doc"),
    "srs": ("software requirements specification", "software requirement spec"),
    "brd": ("business requirements document",),
    "frd": ("functional requirements document",),
    "jira": ("jira ticket", "issue", "defect", "bug ticket"),
    "flaky": ("flake", "flakiness", "flaky test", "intermittent", "retry", "retried"),
    "ci": ("continuous integration", "pipeline", "jenkins", "build"),
    "pom.xml": ("maven", "surefire", "testng suite"),
    "playwright": ("pw", "playwright framework"),
    "selenium": ("selenium webdriver", "webdriver"),
    "locator": ("selector", "xpath", "css selector"),
    "wait": ("explicit wait", "implicit wait", "sleep", "waith elpers", "waithelper"),
    "standup": ("daily standup", "daily scrum", "sync"),
    "sprint": ("iteration", "sprint planning"),
    "vwo": ("visual website optimizer", "app.vwo.com"),
    "allure": ("allure report", "allure results"),
    "mcp": ("model context protocol",),
    "ghcp": ("github copilot", "copilot"),
}

_TERM_TO_SYNONYMS: dict[str, tuple[str, ...]] = {}
for _canonical, _variants in GLOSSARY.items():
    for _term in (_canonical, *_variants):
        _TERM_TO_SYNONYMS[_term] = tuple({_canonical, *_variants})

_TERM_PATTERN = re.compile(
    r"\b(" + "|".join(sorted((re.escape(t) for t in _TERM_TO_SYNONYMS), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def clean_text(raw: str) -> str:
    """Normalise whitespace so chunk budgets mean the same thing everywhere.

    NFKC (not NFC) because PDF extractors emit ligatures and full-width forms -
    ``\\ufb01`` must become ``fi`` or the word is unsearchable.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00ad", "").replace("\ufeff", "")
    text = unicodedata.normalize("NFKC", text)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


def strip_log_prefix(line: str) -> tuple[str, str]:
    """Split a CI log line into (timestamp, remainder); timestamp may be empty."""
    for pattern in (_LOG_TIMESTAMP, _BRACKET_TIMESTAMP):
        match = pattern.match(line)
        if match:
            stamp = match.group(0).strip().strip("[]")
            return stamp, line[match.end() :]
    return "", line


def is_page_furniture(line: str) -> bool:
    """True for page numbers and similar PDF noise."""
    stripped = line.strip()
    return bool(stripped) and bool(_PAGE_NUMBER.match(stripped))


def dehyphenate(text: str) -> str:
    """Rejoin words the PDF extractor split across a line break."""
    return re.sub(r"(\w)-\n(\w)", r"\1\2", text)


def scrub_pii(text: str) -> str:
    """Redact credentials and personal data before anything is embedded."""
    text = _SECRET.sub(lambda m: f"{m.group(1)}=[REDACTED]", text)
    text = _EMAIL.sub("[EMAIL]", text)
    text = _IPV4.sub("[IP]", text)
    return text


_CODE_SECRET = re.compile(
    r"(?i)\b(pass(?:word|wd)?|secret|api[_-]?key|access[_-]?token|auth[_-]?token"
    r"|private[_-]?key|client[_-]?secret)\b\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s;,)]+)"
)


def clean_code(raw: str) -> str:
    """Cleanup for source code: **indentation must survive**.

    ``clean_text`` strips every line, which is correct for prose and fatal for code -
    a Python file loses its structure and no longer parses. Trailing whitespace and
    encoding artifacts still go, leading whitespace stays.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
    text = unicodedata.normalize("NFKC", text)
    text = _ANSI.sub("", text)
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip("\n")


def scrub_code_secrets(text: str) -> str:
    """Narrower than ``scrub_pii`` on purpose.

    Only ``key = value`` assignments are redacted, never ``key: Type`` - in TypeScript
    a ``token: string`` annotation is not a secret, and redacting it would damage the
    code the user is trying to retrieve. IP addresses are left alone because they are
    legitimate test data.
    """
    text = _CODE_SECRET.sub(lambda m: f'{m.group(1)} = "[REDACTED]"', text)
    return _EMAIL.sub("[EMAIL]", text)


def content_hash(text: str) -> str:
    import hashlib

    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()


def expand_query(query: str) -> str:
    """Append canonical QA terminology so a short question can match long documents."""
    extra: list[str] = []
    for match in _TERM_PATTERN.finditer(query):
        for synonym in _TERM_TO_SYNONYMS.get(match.group(0).lower(), ()):
            if synonym.lower() not in query.lower() and synonym not in extra:
                extra.append(synonym)
    if not extra:
        return query
    return f"{query} ({', '.join(extra[:8])})"


def guess_updated_at(text: str) -> str:
    """Pull the newest ``Updated:`` / ISO date out of a document header."""
    patterns = (
        r"Updated:\s*([0-9]{2}/[A-Za-z]{3}/[0-9]{2})",
        r"Updated:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})",
        r"Last edited:\s*([0-9]{4}-[0-9]{2}-[0-9]{2})",
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+Z)",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""
