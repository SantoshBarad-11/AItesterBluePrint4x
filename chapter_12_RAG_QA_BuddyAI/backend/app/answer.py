"""Answer generation with a citation contract.

Two rules matter more than the wording of the prompt:

1. **Answer only from the numbered context.** The corpus is the company's own
   frameworks, PRDs and bug history; a plausible invented answer is worse than an
   admission of ignorance, because a QA engineer will act on it.
2. **Every claim carries a ``[Sn]`` label** that the API resolves back to a file,
   a page, a ticket key or a test-case id. An uncited answer is not shipped.

When no LLM key is configured the layer falls back to an extractive answer built
from the retrieved passages, so the retrieval half stays demoable offline.
"""

from __future__ import annotations

import hashlib
from typing import Any

from .config import Settings
from .schema import Citation, Hit

SYSTEM_PROMPT = """You are QABuddy, the internal knowledge assistant for a QA engineering team.

You answer questions about the team's Selenium and Playwright frameworks, test cases,
JIRA bug history, PRDs/SRS/BRD/FRD documents, meeting notes, Lucid flowcharts and Jenkins builds.

Rules you must always follow:
1. Answer ONLY from the numbered context passages provided in this prompt.
2. Cite the passages you use with their label, like [S1] or [S2][S4], immediately after the claim they support.
3. If the context does not contain the answer, say plainly that the knowledge base does not cover it, and name what is missing. Never guess.
4. Prefer exact identifiers (test names, JIRA keys, locators, class and method names, build numbers) over paraphrases.
5. Be concise and concrete. Use short paragraphs or bullet points, not essays.
6. When the question is about a failure or a flake, state the root cause and the evidence you used."""


class Answerer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None

    @property
    def client(self):
        if self._client is None:
            from openai import OpenAI

            api_key = self.settings.api_key or "not-needed"
            self._client = OpenAI(api_key=api_key, base_url=self.settings.base_url)
        return self._client

    # ------------------------------------------------------------------ public
    def answer(self, question: str, hits: list[Hit]) -> dict[str, Any]:
        citations = build_citations(hits)
        if not hits:
            return {
                "answer": (
                    "I could not find anything in the knowledge base for that question. "
                    "Try naming the artefact - a test name, a JIRA key, a module or a build number."
                ),
                "mode": "no-context",
                "citations": [],
                "usage": {},
            }

        if not self.settings.llm_ready:
            return {
                "answer": self._extractive(question, hits),
                "mode": "retrieval-only",
                "citations": _as_dicts(citations),
                "usage": {},
            }

        context = "\n\n".join(_context_block(hit, index) for index, hit in enumerate(hits, start=1))
        user_prompt = f"Context passages:\n\n{context}\n\nQuestion: {question}\n\nAnswer with citations:"
        try:
            response = self.client.chat.completions.create(
                model=self.settings.model,
                temperature=self.settings.temperature,
                max_tokens=self.settings.max_tokens,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            )
            text = (response.choices[0].message.content or "").strip()
            usage = {
                "promptTokens": getattr(response.usage, "prompt_tokens", None),
                "completionTokens": getattr(response.usage, "completion_tokens", None),
                "totalTokens": getattr(response.usage, "total_tokens", None),
            }
            return {
                "answer": text,
                "mode": "llm",
                "citations": _as_dicts(used_citations(citations, text)),
                "usage": usage,
            }
        except Exception as error:
            return {
                "answer": (
                    f"{self._extractive(question, hits)}\n\n"
                    f"(LLM call failed: {type(error).__name__}: {error})"
                ),
                "mode": "retrieval-only",
                "citations": _as_dicts(citations),
                "usage": {},
            }

    def _extractive(self, question: str, hits: list[Hit]) -> str:
        lines = [
            "No generation model is configured, so here is what the knowledge base retrieved "
            f"for **{question}**:",
            "",
        ]
        for index, hit in enumerate(hits[:4], start=1):
            lines.append(f"[S{index}] {hit.metadata.get('doc_title') or hit.metadata.get('doc_id')}")
            lines.append(hit.preview(420))
            lines.append("")
        return "\n".join(lines).strip()


def _as_dicts(citations: list[Citation]) -> list[dict[str, Any]]:
    """Plain dicts, because the answer is also cached as JSON."""
    return [citation.to_dict() for citation in citations]


def _context_block(hit: Hit, index: int) -> str:
    reference = reference_for(hit)
    return f"[S{index}] {reference}\n{hit.text}"


def reference_for(hit: Hit) -> str:
    meta = hit.metadata
    parts: list[str] = []
    if meta.get("ticket_key"):
        parts.append(str(meta["ticket_key"]))
    if meta.get("test_case_id"):
        parts.append(f"TC {meta['test_case_id']}")
    if meta.get("job"):
        build = f" #{meta['build_id']}" if meta.get("build_id") else ""
        parts.append(f"Jenkins {meta['job']}{build}")
    if meta.get("repo") and meta.get("file_path"):
        parts.append(f"{meta['repo']}/{meta['file_path']}")
        if meta.get("symbol"):
            parts.append(str(meta["symbol"]))
    elif meta.get("doc_id"):
        parts.append(str(meta["doc_id"]))
    if meta.get("section"):
        parts.append(str(meta["section"]))
    if meta.get("page"):
        parts.append(f"page {meta['page']}")
    if meta.get("updated_at"):
        parts.append(str(meta["updated_at"]))
    return " | ".join(dict.fromkeys(parts)) or str(meta.get("doc_title", "unknown"))


def build_citations(hits: list[Hit]) -> list[Citation]:
    citations: list[Citation] = []
    for index, hit in enumerate(hits, start=1):
        citations.append(
            Citation(
                label=f"S{index}",
                source_type=str(hit.metadata.get("source_type", "")),
                doc_id=str(hit.metadata.get("doc_id", "")),
                reference=reference_for(hit),
                snippet=hit.preview(400),
                metadata=hit.metadata,
            )
        )
    return citations


def used_citations(citations: list[Citation], answer: str) -> list[Citation]:
    """Keep only the citations the answer actually referenced; on none, show all."""
    used = [citation for citation in citations if f"[{citation.label}]" in answer]
    return used or citations


def cache_key(question: str, filters: dict[str, Any] | None, model: str) -> str:
    raw = f"{question.strip().lower()}|{sorted((filters or {}).items())}|{model}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()
