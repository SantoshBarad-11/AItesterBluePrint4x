"""LLM clients.

DeepSeek is reached through its OpenAI-compatible endpoint. A local Ollama
model can be used instead (``LLM_PROVIDER=ollama``) which keeps the document
entirely on this machine.
"""

from __future__ import annotations

import httpx
from openai import OpenAI

from .config import Settings
from .store import Hit

SYSTEM_PROMPT = (
    "You are a retrieval-augmented assistant answering questions about a "
    "confidential Product Requirements Document (VWO Login Dashboard).\n"
    "Answer ONLY using the numbered context passages supplied by the user.\n"
    "Cite the passages you rely on inline, as [1], [2] — using the passage numbers.\n"
    "If the context does not contain the answer, say so plainly; never invent details.\n"
    "Keep answers concise: a short paragraph, or bullets when listing requirements."
)


class LLMError(RuntimeError):
    """Raised when the configured provider cannot answer."""


def build_context(hits: list[Hit], char_budget: int = 6000) -> str:
    blocks: list[str] = []
    used = 0
    for hit in hits:
        block = f"[{hit.rank}] (page {hit.page}, similarity {hit.score:.3f})\n{hit.text.strip()}"
        if used + len(block) > char_budget and blocks:
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks)


def _deepseek(settings: Settings, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
    if not settings.api_key:
        raise LLMError("DEEPSEEK_API_KEY is not set; add it to docs/.env")
    client = OpenAI(api_key=settings.api_key, base_url=settings.base_url, timeout=90.0)
    response = client.chat.completions.create(
        model=settings.model,
        messages=messages,
        temperature=0.1,
    )
    usage = getattr(response, "usage", None)
    return (response.choices[0].message.content or "").strip(), {
        "promptTokens": getattr(usage, "prompt_tokens", 0) or 0,
        "completionTokens": getattr(usage, "completion_tokens", 0) or 0,
        "totalTokens": getattr(usage, "total_tokens", 0) or 0,
    }


def _ollama(settings: Settings, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
    try:
        response = httpx.post(
            f"{settings.ollama_base_url}/api/chat",
            json={"model": settings.ollama_model, "messages": messages, "stream": False},
            timeout=120.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMError(f"Ollama request failed: {exc}") from exc
    payload = response.json()
    return (payload.get("message", {}).get("content") or "").strip(), {
        "promptTokens": payload.get("prompt_eval_count", 0) or 0,
        "completionTokens": payload.get("eval_count", 0) or 0,
        "totalTokens": (payload.get("prompt_eval_count", 0) or 0)
        + (payload.get("eval_count", 0) or 0),
    }


def answer(settings: Settings, query: str, hits: list[Hit]) -> tuple[str, dict[str, int]]:
    """Ask the configured provider to answer ``query`` from the retrieved passages."""
    if not hits:
        return "I could not find anything relevant in the document for that question.", {
            "promptTokens": 0,
            "completionTokens": 0,
            "totalTokens": 0,
        }

    user_prompt = (
        f"Context passages:\n\n{build_context(hits)}\n\n"
        f"Question: {query}\n\n"
        "Answer using only the passages above, citing them as [n]."
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    if settings.provider == "ollama":
        return _ollama(settings, messages)
    return _deepseek(settings, messages)
