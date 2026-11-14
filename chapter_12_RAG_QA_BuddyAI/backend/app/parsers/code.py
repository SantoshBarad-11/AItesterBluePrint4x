"""Code chunking.

Retrieval over a repository fails for one reason above all others: the chunk has
no idea where it came from. A method body alone embeds poorly, because the words
that make it findable ("which class? which page object? which repo?") live in the
lines above it. So every code chunk here is prefixed with a breadcrumb
``repo / path :: Class.method`` before it is embedded.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from ..chunkers import window_text
from ..config import Settings
from ..normalize import clean_code, scrub_code_secrets
from ..schema import Chunk
from .common import base_metadata, read_text

LANGUAGES = {
    ".java": "java",
    ".kt": "kotlin",
    ".cs": "csharp",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".py": "python",
    ".go": "go",
    ".rb": "ruby",
}

CONFIG_SUFFIXES = {".xml", ".json", ".properties", ".yml", ".yaml", ".gradle", ".toml", ".ini", ".env.example"}

_CODE_SUFFIXES = set(LANGUAGES) | CONFIG_SUFFIXES

_TYPE_DECL = re.compile(r"\b(class|interface|enum|record|object)\s+(\w+)")
_FUNC_DECL = re.compile(
    r"(?:^|\n)\s*(?:@\w+(?:\([^)]*\))?\s*)*"
    r"(?:(?:public|private|protected|static|final|abstract|synchronized|async|export|default|override)\s+)*"
    r"(?:[\w<>\[\],.?.\s]+?\s+)?(\w+)\s*\("
)


def handles(suffix: str) -> bool:
    return suffix.lower() in _CODE_SUFFIXES


def parse(
    path: Path,
    *,
    source_type: str,
    source_name: str,
    doc_id: str,
    repo: str,
    settings: Settings,
) -> list[Chunk]:
    text = scrub_code_secrets(clean_code(read_text(path)))
    if not text:
        return []

    language = LANGUAGES.get(path.suffix.lower(), "config")
    size, overlap = settings.chunk_window("code")
    rel_path = doc_id.split("/", 1)[-1] if "/" in doc_id else doc_id
    if repo and rel_path.startswith(f"{repo}/"):
        rel_path = rel_path[len(repo) + 1 :]
    breadcrumb = f"{repo} / {rel_path}" if repo else rel_path

    if path.suffix.lower() == ".py":
        units = _python_units(text)
    elif language in {"java", "kotlin", "csharp", "typescript", "javascript", "go", "rb"}:
        units = _brace_units(text, language)
    else:
        units = []

    if not units:
        units = [(path.stem, text)]

    chunks: list[Chunk] = []
    for symbol, body in units:
        header = f"{breadcrumb} :: {symbol}" if symbol else breadcrumb
        for window in window_text(body, size, overlap):
            chunks.append(
                Chunk(
                    text=f"{header}\n---\n{window.text}",
                    metadata=base_metadata(
                        source_type=source_type,
                        source_name=source_name,
                        doc_id=doc_id,
                        doc_title=path.name,
                        repo=repo,
                        file_path=rel_path,
                        language=language,
                        symbol=symbol,
                        chunk_index=len(chunks),
                    ),
                )
            )
    return chunks


def _python_units(text: str) -> list[tuple[str, str]]:
    """Use the real parser for Python: exact symbols and line numbers."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []

    lines = text.split("\n")
    units: list[tuple[str, str]] = []

    preamble_end = min((node.lineno for node in tree.body if not isinstance(node, ast.Expr)), default=1) - 1
    preamble = "\n".join(lines[:preamble_end]).strip()
    if preamble:
        units.append(("module", preamble))

    for node in tree.body:
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            block = "\n".join(lines[node.lineno - 1 : node.end_lineno])
            units.append((node.name, block))
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                        inner = "\n".join(lines[child.lineno - 1 : child.end_lineno])
                        units.append((f"{node.name}.{child.name}", inner))
    return units


def _brace_units(text: str, language: str) -> list[tuple[str, str]]:
    """Brace-match the top levels of a C-like file into class/method units."""
    blocks = _blocks(text)
    type_name = ""
    top_type = next((block for block in blocks if block[2] == 0 and _TYPE_DECL.search(block[0])), None)
    if top_type is not None:
        match = _TYPE_DECL.search(top_type[0])
        type_name = match.group(2) if match else ""

    # The preamble is everything before the first top-level block: package and imports,
    # nothing else. Cutting it at the "class" keyword instead leaves a stray "public ".
    first_top = next((block for block in blocks if block[2] == 0), None)
    cut = top_type or first_top
    preamble = text[: cut[3]].strip() if cut else text.strip()

    units: list[tuple[str, str]] = []
    if preamble:
        units.append(("imports", preamble))
    for declaration, body, depth, _start in blocks:
        if depth > 1:
            continue
        name = _symbol_name(declaration, type_name, body)
        if name:
            units.append((name, body))
    return units


def _blocks(text: str) -> list[tuple[str, str, int, int]]:
    """Return ``(declaration, block_text, nesting_depth, start_offset)`` per brace block.

    The scanner skips string literals and comments, because real code is full of both -
    ``String.format("{0}")`` and ``// TODO: handle }`` break a naive matcher, and a
    broken matcher silently attributes chunks to the wrong class, which is worse than
    producing no chunk at all.
    """
    blocks: list[tuple[str, str, int, int]] = []
    stack: list[tuple[str, int, int]] = []  # (declaration, start, depth)
    statement_start = 0
    depth = 0
    index = 0
    total = len(text)

    while index < total:
        char = text[index]
        if char in "\"'`":
            index = _skip_string(text, index)
            continue
        if char == "/" and index + 1 < total:
            following = text[index + 1]
            if following == "/":
                newline = text.find("\n", index)
                index = total if newline == -1 else newline
                continue
            if following == "*":
                closing = text.find("*/", index + 2)
                index = total if closing == -1 else closing + 2
                continue

        if char == "{":
            declaration = text[statement_start:index].strip()
            stack.append((declaration, statement_start, depth))
            depth += 1
            statement_start = index + 1
        elif char == "}":
            if stack:
                declaration, start, open_depth = stack.pop()
                depth = max(0, depth - 1)
                blocks.append((declaration, text[start : index + 1].strip(), open_depth, start))
            statement_start = index + 1
        elif char == ";":
            statement_start = index + 1
        index += 1

    return blocks


def _skip_string(text: str, index: int) -> int:
    """Advance past a string literal, returning the index after its closing quote."""
    quote = text[index]
    index += 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == quote:
            return index + 1
        if char == "\n":
            # Unterminated (or a multi-line template literal we do not model).
            return index
        index += 1
    return index


def _symbol_name(header: str, type_name: str, body: str) -> str:
    """Derive ``Class.method`` (or ``method``) from a declaration header."""
    last_line = next((line for line in reversed(header.split("\n")) if line.strip()), "")
    func = _FUNC_DECL.search("\n" + last_line)
    inner_type = _TYPE_DECL.search(header)

    if inner_type:
        inner = inner_type.group(2)
        owner = f"{type_name}.{inner}" if type_name and inner != type_name else inner
        return owner
    if func:
        name = func.group(1)
        if name in {"if", "for", "while", "switch", "catch", "try", "return", "new", "synchronized", "else"}:
            return ""
        return f"{type_name}.{name}" if type_name else name
    # Anonymous blocks are already inside the enclosing class chunk, so emitting them
    # again would only create duplicate symbols.
    return ""
