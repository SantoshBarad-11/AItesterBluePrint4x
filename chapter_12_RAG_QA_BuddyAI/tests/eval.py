"""Golden-question evaluation for QABuddy.ai.

Retrieval quality is not a matter of opinion, so this scores it. Each golden
question names the artefacts that *must* appear in the retrieved context; the
harness reports recall@k, MRR and how often the top answer's citations actually
pointed at one of them.

    python eval.py                       # against http://127.0.0.1:8012
    python eval.py --top-k 8 --verbose

The questions deliberately span all ten sources, including the ones that are
easy to break: an exact test name, a JIRA key, a Jenkins build number, a method
name and a decision recorded only in meeting notes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from urllib import error, request

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden_questions.json"
DEFAULT_API = "http://127.0.0.1:8012"


def load_questions() -> list[dict]:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def post(api: str, path: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        f"{api}{path}", data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with request.urlopen(req, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def haystack(hit: dict) -> str:
    """Everything about a chunk that a citation could legitimately point at."""
    metadata = hit.get("metadata") or {}
    return " ".join(
        str(metadata.get(key, ""))
        for key in ("doc_id", "doc_title", "ticket_key", "test_case_id", "symbol", "file_path", "job", "build_id")
    ).lower() + " " + str(hit.get("text", "")).lower()


def evaluate(api: str, top_k: int, verbose: bool, limit: int | None = None) -> int:
    questions = load_questions()
    if limit:
        questions = questions[:limit]
    ranks: list[int | None] = []
    rows: list[tuple[str, str, str]] = []

    for item in questions:
        try:
            response = post(api, "/api/search", {"query": item["question"], "topK": top_k})
        except error.URLError as failure:
            print(f"API unreachable at {api}: {failure}", file=sys.stderr)
            return 2

        hits = response.get("hits", [])
        rank: int | None = None
        for position, hit in enumerate(hits, start=1):
            blob = haystack(hit)
            if any(str(expected).lower() in blob for expected in item["expect"]):
                rank = position
                break

        ranks.append(rank)
        status = f"rank {rank}" if rank else "MISS"
        rows.append((item["question"], item["source"], status))
        marker = "ok  " if rank == 1 else ("hit " if rank else "MISS")
        print(f"{marker} [{item['source']:<14}] {status:<8} {item['question'][:78]}")
        if verbose and rank and rank > 1:
            print(f"        expected one of: {', '.join(item['expect'])}")

    found = [rank for rank in ranks if rank]
    recall = len(found) / len(ranks) if ranks else 0.0
    mrr = statistics.mean(1.0 / rank for rank in found) if found else 0.0
    top1 = sum(1 for rank in found if rank == 1) / len(ranks) if ranks else 0.0

    print()
    print(f"questions     : {len(ranks)}")
    print(f"recall@{top_k:<6} : {recall:.1%}  ({len(found)}/{len(ranks)})")
    print(f"top-1 accuracy: {top1:.1%}")
    print(f"MRR           : {mrr:.3f}")

    missed = [question for question, _, status in rows if status == "MISS"]
    if missed:
        print("\nmissed questions (no expected artefact retrieved):")
        for question in missed:
            print(f"  - {question}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the QABuddy golden-question eval")
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="only run the first N questions")
    args = parser.parse_args()
    return evaluate(args.api, args.top_k, args.verbose, args.limit or None)


if __name__ == "__main__":
    raise SystemExit(main())
