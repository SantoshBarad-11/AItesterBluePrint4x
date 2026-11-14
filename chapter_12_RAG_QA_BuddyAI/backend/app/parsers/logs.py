"""CI log parsing - the source that must *not* be embedded raw.

A Jenkins console log is 95% noise and 5% the failure you actually want. Feeding
whole logs into a vector database burns embedding budget, pollutes retrieval and
still fails to answer "why did build 142 fail", because the answer is four lines
buried in ten thousand.

So the parser extracts failure blocks - test name, exception, stack head, build
number - and embeds *those*, while keeping a pointer back to the raw file. Each
failure also gets a normalised signature, which is what makes cross-build flaky
detection possible later.

Two output dialects are handled, because the two frameworks in this company print
very differently:

* **Maven / Surefire** (the Selenium job) - ``FAILED:``, ``[ERROR]  Class.test:62
  » Timeout ...`` and a ``Tests run: 4, Failures: 2`` summary.
* **Playwright** (the e2e job) - ``✘ 3 [chromium] › path:line › title (5.0s)``
  result lines, numbered detail blocks containing ``Error: expect(received)...``,
  and ``1 failed / 1 flaky / 14 passed`` counters. A test that fails and then
  passes on a retry is reported as **flaky**, which is the single most valuable
  signal in the whole log.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..config import Settings
from ..normalize import strip_ansi, strip_log_prefix
from ..schema import Chunk
from .common import base_metadata, prepare

# ------------------------------------------------------------------ Maven style
_FAILED_LINE = re.compile(r"^(?:FAILED|FAIL)\s*:\s*(?P<test>\S+)")
_MAVEN_ERROR = re.compile(r"^\[ERROR\]\s{2,}(?P<test>[\w.$]+(?::\d+)?)\s*(?:»|>>|:)\s*(?P<msg>.+)$")
_EXCEPTION = re.compile(
    r"^(?P<type>(?:[\w.]+\.)?\w*(?:Exception|Error|Failure))\b[:\s]*(?P<message>.*)$",
    re.MULTILINE,  # bodies are multi-line; without this only the first line is searched
)
_SUMMARY = re.compile(
    r"Tests run:\s*(?P<tests>\d+),\s*Failures:\s*(?P<failures>\d+)"
    r"(?:,\s*Errors:\s*(?P<errors>\d+))?(?:,\s*Skips:\s*(?P<skips>\d+))?"
)

# ------------------------------------------------------------- Playwright style
_PW_RESULT = re.compile(
    r"^\s*(?P<mark>[✘×✓√])\s+(?P<index>\d+)\s+\[(?P<project>[^\]]+)\]\s+›\s+"
    r"(?P<location>[^›]+?)\s+›\s+(?P<title>.+?)\s*(?:\((?P<duration>[^)]*)\))?$"
)
_PW_DETAIL = re.compile(
    r"^\s*(?P<index>\d+)\)\s+\[(?P<project>[^\]]+)\]\s+›\s+(?P<location>[^›]+?)\s+›\s+(?P<title>.+?)\s*$"
)
_PW_COUNT = re.compile(
    r"^\s*(?P<count>\d+)\s+(?P<status>failed|flaky|passed|skipped|did not run)\b", re.IGNORECASE
)
_RETRY = re.compile(r"\(retry #(?P<attempt>\d+)\)")
_EXPECT = re.compile(r"^\s*(?P<label>Expected|Received|Actual):\s*(?P<value>.*\S)\s*$")
_SOURCE_LINE = re.compile(r"^\s*>?\s*(?P<line>\d+)\s*\|\s*(?P<code>.*\S)\s*$")
_DETAIL_STOP = re.compile(r"^\s*(?:\d+\)\s|\d+\s+(?:failed|flaky|passed|skipped)\b|\[Pipeline\]|Finished:)")

# ------------------------------------------------------------------- shared
_BUILD_NO = re.compile(r"_(?P<build>\d+)$")
# Anything that ends a failure body. "Tests run:" and a fresh log4j line matter as much
# as PASSED/FAILED: Surefire prints its summary between the stack trace and the next
# marker, and a new test's log line means the previous failure is over. Without these
# the summary line gets swallowed into the failure excerpt and never parsed.
_RESULT_LINE = re.compile(
    r"^(PASSED|FAILED|SKIPPED|\[INFO\]|\[ERROR\]|\[Pipeline\]|=|-{3,}|Finished:|ERROR:"
    r"|Tests run:|\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})"
)
_FINISHED = re.compile(r"^\s*Finished:\s*(?P<result>\w+)")


def handles(suffix: str) -> bool:
    return suffix.lower() in {".log", ".txt", ".xml"}


def parse(
    path: Path, *, source_type: str, source_name: str, doc_id: str, settings: Settings
) -> list[Chunk]:
    if path.suffix.lower() == ".xml":
        chunks = _parse_surefire(path, source_type=source_type, source_name=source_name, doc_id=doc_id)
        if chunks:
            return chunks
    return _parse_console_log(path, source_type=source_type, source_name=source_name, doc_id=doc_id)


# --------------------------------------------------------------- Jenkins console
def _parse_console_log(
    path: Path, *, source_type: str, source_name: str, doc_id: str
) -> list[Chunk]:
    lines = strip_ansi(path.read_text(encoding="utf-8", errors="replace")).split("\n")
    job, build = _job_and_build(path)

    maven_failures: list[dict[str, str]] = []
    playwright: dict[str, dict] = {}
    maven_summary: dict[str, str] = {}
    counters: dict[str, str] = {}
    finished = ""
    first_timestamp = ""
    last_timestamp = ""

    index = 0
    while index < len(lines):
        timestamp, content = strip_log_prefix(lines[index].strip())
        if timestamp:
            first_timestamp = first_timestamp or timestamp
            last_timestamp = timestamp

        failed = _FAILED_LINE.match(content)
        maven = _MAVEN_ERROR.match(content)
        if failed or maven:
            test = (failed or maven).group("test")  # type: ignore[union-attr]
            message = maven.group("msg") if maven and not failed else ""
            body, cursor = _collect_block(lines, index)
            exception = _EXCEPTION.search(body)
            maven_failures.append(
                {
                    "test": test,
                    "message": message or (exception.group("message") if exception else ""),
                    "exception_type": exception.group("type") if exception else "",
                    "body": body,
                    "timestamp": timestamp,
                }
            )
            index = cursor
            continue

        result = _PW_RESULT.match(content)
        if result:
            entry = playwright.setdefault(
                _clean_title(result.group("title")),
                {"marks": [], "retries": 0, "location": result.group("location").strip(), "duration": ""},
            )
            entry["marks"].append(result.group("mark"))
            retry = _RETRY.search(result.group("title"))
            if retry:
                entry["retries"] = max(entry["retries"], int(retry.group("attempt")))
            entry["duration"] = (result.group("duration") or entry["duration"] or "").strip()
            index += 1
            continue

        detail = _PW_DETAIL.match(content)
        if detail:
            body, cursor = _collect_block(lines, index, stop=_DETAIL_STOP)
            entry = playwright.setdefault(
                _clean_title(detail.group("title")),
                {"marks": [], "retries": 0, "location": detail.group("location").strip(), "duration": ""},
            )
            entry["body"] = body
            entry["expectation"] = _expectation(body)
            index = cursor
            continue

        count = _PW_COUNT.match(content)
        if count:
            counters[count.group("status").lower()] = count.group("count")

        found_summary = _SUMMARY.search(content)
        if found_summary:
            maven_summary = {key: value or "0" for key, value in found_summary.groupdict().items()}

        final = _FINISHED.match(content)
        if final:
            finished = final.group("result")
        index += 1

    flaky = {title: entry for title, entry in playwright.items() if _is_flaky(entry)}
    broken = {title: entry for title, entry in playwright.items() if _is_broken(entry)}
    maven_failures = _merge_failures(maven_failures)

    common = base_metadata(
        source_type=source_type,
        source_name=source_name,
        doc_id=doc_id,
        doc_title=f"{job} build #{build}" if build else job,
        job=job,
        build_id=build,
        build_result=finished,
        started_at=first_timestamp,
        finished_at=last_timestamp,
        # The console is the evidence behind every chunk here; keep the pointer.
        raw_log=path.name,
    )

    summary_lines = [f"CI build {job} #{build}".strip(), f"Result: {finished or 'unknown'}"]
    if maven_summary:
        summary_lines.append(
            "Tests run: {tests}, Failures: {failures}, Errors: {errors}, Skips: {skips}".format(
                tests=maven_summary.get("tests", "?"),
                failures=maven_summary.get("failures", "?"),
                errors=maven_summary.get("errors", "0"),
                skips=maven_summary.get("skips", "0"),
            )
        )
    if counters:
        summary_lines.append(
            "Playwright results: " + ", ".join(f"{count} {status}" for status, count in sorted(counters.items()))
        )
    failed_names = sorted(
        {item["test"] for item in maven_failures}
        | {title for title, entry in playwright.items() if any(mark in {"✘", "×"} for mark in entry["marks"])}
    )
    if failed_names:
        summary_lines.append("Failed tests: " + ", ".join(failed_names))
    if flaky:
        summary_lines.append("Flaky tests (passed only after a retry): " + ", ".join(sorted(flaky)))

    chunks: list[Chunk] = []
    if len(summary_lines) > 2 or failed_names or flaky:
        chunks.append(
            Chunk(
                text="\n".join(summary_lines),
                metadata={**common, "chunk_index": 0, "part": "build_summary"},
            )
        )

    for failure in maven_failures:
        chunks.append(
            _failure_chunk(
                common,
                position=len(chunks),
                job=job,
                build=build,
                test=failure["test"],
                location="",
                exception_type=failure["exception_type"],
                message=failure["message"],
                body=failure["body"],
                kind="failure",
                retries=0,
            )
        )

    for title, entry in sorted(broken.items()):
        message = _first_error(entry.get("body", "")) or entry.get("expectation", "")
        chunks.append(
            _failure_chunk(
                common,
                position=len(chunks),
                job=job,
                build=build,
                test=title,
                location=entry.get("location", ""),
                exception_type=_exception_type(entry.get("body", "")),
                message=message,
                body=entry.get("body", ""),
                kind="failure",
                retries=entry.get("retries", 0),
            )
        )

    for title, entry in sorted(flaky.items()):
        chunks.append(
            _failure_chunk(
                common,
                position=len(chunks),
                job=job,
                build=build,
                test=title,
                location=entry.get("location", ""),
                exception_type=_exception_type(entry.get("body", "")),
                message=_first_error(entry.get("body", "")) or entry.get("expectation", ""),
                body=entry.get("body", ""),
                kind="flaky",
                retries=entry.get("retries", 0),
            )
        )
    return chunks


def _failure_chunk(
    common: dict,
    *,
    position: int,
    job: str,
    build: str,
    test: str,
    location: str,
    exception_type: str,
    message: str,
    body: str,
    kind: str,
    retries: int,
) -> Chunk:
    if kind == "flaky":
        heading = (
            f"CI flaky test in {job} #{build}: failed then passed on retry "
            f"({retries} retr{'y' if retries == 1 else 'ies'})"
        )
    else:
        heading = f"CI failure in {job} #{build}"

    lines = [heading, f"Test: {test}"]
    if location:
        lines.append(f"Spec: {location}")
    lines.append(f"Exception: {exception_type or 'unknown'}")
    if kind == "flaky":
        lines.append(f"Retries before passing: {retries}")
    if message:
        lines.append(f"Message: {prepare(message)[:400]}")
    lines.extend(["", "Log excerpt:", prepare(body)[:1600]])

    return Chunk(
        text="\n".join(lines),
        metadata={
            **common,
            "chunk_index": position,
            "part": kind,
            "test_name": test,
            "test_file": location.split(":")[0] if location else "",
            "exception_type": exception_type,
            "retries": retries,
            "failure_signature": _signature(test, exception_type, message),
        },
    )


def _test_key(name: str) -> str:
    """Identify a test by class + method, ignoring package and line number.

    Surefire reports the same failure three ways - ``FAILED: a.b.C.test``,
    ``[ERROR]   C.test:62 » Timeout`` and an entry in the summary - so the key has
    to collapse them or the build summary lists one test three times.
    """
    cleaned = re.sub(r":\d+$", "", name.strip())
    parts = cleaned.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else cleaned


def _merge_failures(items: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for item in items:
        key = _test_key(item["test"])
        current = merged.get(key)
        if current is None:
            merged[key] = {**item, "test": key}
            continue
        # Keep the richest stack trace and any message the other report supplied.
        if len(item.get("body", "")) > len(current.get("body", "")):
            current["body"] = item["body"]
        for field in ("message", "exception_type"):
            if not current.get(field) and item.get(field):
                current[field] = item[field]
    return list(merged.values())


def _job_and_build(path: Path) -> tuple[str, str]:
    match = _BUILD_NO.search(path.stem)
    if match:
        return path.stem[: match.start()], match.group("build")
    return path.stem, ""


def _clean_title(title: str) -> str:
    return _RETRY.sub("", title).strip()


def _is_flaky(entry: dict) -> bool:
    """A test that failed and then passed on a retry inside the same build."""
    marks = entry["marks"]
    return any(mark in {"✘", "×"} for mark in marks) and any(mark in {"✓", "√"} for mark in marks)


def _is_broken(entry: dict) -> bool:
    marks = entry["marks"]
    return bool(marks) and all(mark in {"✘", "×"} for mark in marks)


def _collect_block(
    lines: list[str], start: int, stop: re.Pattern[str] = _RESULT_LINE, limit: int = 60
) -> tuple[str, int]:
    """Collect a failure body, stopping *at* the next result marker or detail block.

    The returned cursor points at the stopping line rather than past it, so the main
    loop still sees the marker - that is how a trailing ``Finished: FAILURE`` and the
    Playwright counters get parsed instead of being swallowed into a failure body.
    """
    block = [strip_log_prefix(lines[start].strip())[1]]
    cursor = start + 1
    while cursor < len(lines) and cursor < start + limit:
        _, content = strip_log_prefix(lines[cursor].strip())
        if content and stop.match(content):
            break
        if content:
            block.append(content)
        cursor += 1
    return "\n".join(block), cursor


def _expectation(body: str) -> str:
    """Pull the assertion detail out of a Playwright/Jest failure block."""
    parts = [
        f"{match.group('label')}: {match.group('value')}"
        for line in body.split("\n")
        if (match := _EXPECT.match(line))
    ]
    source = next(
        (
            f"line {match.group('line')}: {match.group('code')}"
            for line in body.split("\n")
            if (match := _SOURCE_LINE.match(line))
        ),
        "",
    )
    if source:
        parts.append(source)
    return " | ".join(parts)


def _first_error(body: str) -> str:
    for line in body.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("Error:", "AssertionError", "TimeoutError")):
            return stripped[:300]
    return ""


def _exception_type(body: str) -> str:
    match = _EXCEPTION.search(body)
    if match:
        return match.group("type")
    if "expect(" in body:
        return "AssertionError"
    return ""


def _signature(test: str, exception_type: str, message: str) -> str:
    """Normalise a failure so the same flake across builds hashes identically."""
    normalised = re.sub(r"\d+", "N", message.lower())
    normalised = re.sub(r"\s+", " ", normalised)[:160]
    leaf = test.split("›")[-1].strip().split(".")[-1]
    return hashlib.sha1(f"{leaf}|{exception_type}|{normalised}".encode("utf-8")).hexdigest()[:12]


# --------------------------------------------------------------- Surefire XML
def _parse_surefire(
    path: Path, *, source_type: str, source_name: str, doc_id: str
) -> list[Chunk]:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return []

    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if not suites:
        return []

    total = failures = errors = skipped = 0
    failure_chunks: list[Chunk] = []
    suite_names: list[str] = []

    for suite in suites:
        name = suite.get("name", "")
        suite_names.append(name)
        total += int(suite.get("tests", 0) or 0)
        failures += int(suite.get("failures", 0) or 0)
        errors += int(suite.get("errors", 0) or 0)
        skipped += int(suite.get("skipped", 0) or 0)
        for case in suite.iter("testcase"):
            problem = case.find("failure") if case.find("failure") is not None else case.find("error")
            if problem is None:
                continue
            test_name = f"{case.get('classname', '')}.{case.get('name', '')}".strip(".")
            message = problem.get("message") or (problem.text or "").strip()[:400]
            exception_type = problem.get("type", "")
            failure_chunks.append(
                Chunk(
                    text=(
                        f"Surefire failure in {name}\nTest: {test_name}\n"
                        f"Exception: {exception_type}\nMessage: {prepare(message)[:400]}\n\n"
                        f"Trace head:\n{prepare((problem.text or '').strip())[:900]}"
                    ),
                    metadata=base_metadata(
                        source_type=source_type,
                        source_name=source_name,
                        doc_id=doc_id,
                        doc_title=path.name,
                        suite=name,
                        test_name=test_name,
                        exception_type=exception_type,
                        failure_signature=_signature(test_name, exception_type, message),
                        chunk_index=len(failure_chunks) + 1,
                        part="failure",
                    ),
                )
            )

    summary = Chunk(
        text=(
            f"Surefire report {path.name}\nSuites: {', '.join(filter(None, suite_names))}\n"
            f"Tests run: {total}, Failures: {failures}, Errors: {errors}, Skipped: {skipped}"
        ),
        metadata=base_metadata(
            source_type=source_type,
            source_name=source_name,
            doc_id=doc_id,
            doc_title=path.name,
            suite=", ".join(filter(None, suite_names)),
            tests_run=total,
            failures=failures,
            errors=errors,
            skipped=skipped,
            chunk_index=0,
            part="build_summary",
        ),
    )
    return [summary, *failure_chunks]
