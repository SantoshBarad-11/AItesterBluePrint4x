"""BM25: the lexical half of the hybrid retriever.

Semantic search is bad at the things QA engineers search for most: an exact test
name, ``QAB-102``, ``//h6``, ``TestVWOLogin_03``, a Jenkins build number. BM25 is
excellent at exactly those, which is why the two arms are fused with reciprocal
rank fusion rather than choosing one.

The tokenizer is code-aware: it keeps dotted/hyphenated identifiers whole
(``app.vwo.com``, ``vwo-selenium-regression``) *and* emits their camelCase and
numeric parts, so both ``TestVWOLogin`` and ``login`` find the same chunk.
"""

from __future__ import annotations

import math
import re
from collections import Counter

_WORD = re.compile(r"[A-Za-z0-9_]+")
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:[-./:][A-Za-z0-9_]+)+")
_CAMEL = re.compile(r"([a-z0-9])([A-Z])")

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "has", "have", "how", "i", "in", "is", "it", "its", "me", "my", "of",
    "on", "or", "our", "should", "so", "that", "the", "their", "them", "then",
    "there", "these", "they", "this", "to", "was", "we", "were", "what", "when",
    "where", "which", "while", "who", "why", "will", "with", "you", "your",
}


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in _IDENTIFIER.finditer(text):
        tokens.append(match.group(0).lower())
    for word in _WORD.findall(text):
        lowered = word.lower()
        if lowered in _STOPWORDS or len(lowered) < 2:
            continue
        tokens.append(lowered)
        expanded = _CAMEL.sub(r"\1 \2", word)
        if " " in expanded:
            tokens.extend(part.lower() for part in expanded.split() if len(part) > 1)
    return tokens


class BM25:
    """Standard Okapi BM25 over an in-memory corpus rebuilt from Qdrant."""

    def __init__(self, k1: float = 1.2, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._ids: list[str] = []
        self._lengths: list[int] = []
        self._term_frequencies: list[Counter[str]] = []
        self._document_frequency: Counter[str] = Counter()
        self._average_length = 0.0

    def index(self, ids: list[str], texts: list[str]) -> None:
        self._ids = []
        self._lengths = []
        self._term_frequencies = []
        self._document_frequency = Counter()
        for point_id, text in zip(ids, texts):
            tokens = tokenize(text)
            frequencies = Counter(tokens)
            self._ids.append(point_id)
            self._lengths.append(max(1, len(tokens)))
            self._term_frequencies.append(frequencies)
            for term in frequencies:
                self._document_frequency[term] += 1
        self._average_length = (
            sum(self._lengths) / len(self._lengths) if self._lengths else 0.0
        )

    @property
    def size(self) -> int:
        return len(self._ids)

    def search(self, query: str, top_k: int) -> list[tuple[str, float]]:
        if not self._ids:
            return []
        query_terms = set(tokenize(query))
        if not query_terms:
            return []

        total = len(self._ids)
        scores: dict[int, float] = {}
        for term in query_terms:
            document_frequency = self._document_frequency.get(term)
            if not document_frequency:
                continue
            idf = math.log(1 + (total - document_frequency + 0.5) / (document_frequency + 0.5))
            for position, frequencies in enumerate(self._term_frequencies):
                frequency = frequencies.get(term)
                if not frequency:
                    continue
                length = self._lengths[position]
                denominator = frequency + self.k1 * (
                    1 - self.b + self.b * length / (self._average_length or 1)
                )
                scores[position] = scores.get(position, 0.0) + idf * frequency * (self.k1 + 1) / denominator

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return [(self._ids[position], score) for position, score in ranked[:top_k]]
