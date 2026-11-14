"""Phase 2: the hourly auto-ingestion scheduler.

The expensive part of "keep the knowledge base fresh" is not the timer, it is
knowing *what* changed - and that already exists: every file's content hash lives
in SQLite, so an incremental run re-embeds only what actually differs. This module
is therefore a thin loop around ``Pipeline.ingest(incremental=True)`` plus the
bookkeeping (next run, last run, skips) needed to trust it.

Caveat worth knowing: the timer runs inside the API process, so it must run in
exactly one process. With multiple uvicorn workers, set ``SCHEDULER_ENABLED=false``
and drive ``POST /api/ingest`` from cron or a systemd timer instead - a snippet
for that is in the README.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

# How often the loop wakes to check whether it is due. Small enough that stopping
# the process is responsive, cheap enough to be irrelevant.
_TICK_SECONDS = 5
_MAX_HISTORY = 20


@dataclass
class SchedulerRun:
    started_at: float
    trigger: str
    outcome: str

    def to_dict(self) -> dict:
        return {
            "startedAt": self.started_at,
            "trigger": self.trigger,
            "outcome": self.outcome,
        }


@dataclass
class IngestScheduler:
    """Runs ``trigger()`` every ``interval_minutes`` while the API is alive."""

    trigger: Callable[[], bool]
    interval_minutes: int = 60
    enabled: bool = True
    history: list[SchedulerRun] = field(default_factory=list)
    started_at: float = 0.0
    last_run_at: float = 0.0
    _thread: threading.Thread | None = None
    _stop: threading.Event = field(default_factory=threading.Event)

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        self.started_at = time.time()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=10)
            self._thread = None

    # ------------------------------------------------------------------ loop
    def _loop(self) -> None:
        while not self._stop.wait(_TICK_SECONDS):
            if time.time() - self._due_from() >= self.interval_minutes * 60:
                self.run_now("schedule")

    def _due_from(self) -> float:
        return self.last_run_at or self.started_at or time.time()

    def run_now(self, trigger: str) -> bool:
        """Fire an ingest run; returns False when one is already in progress."""
        started = self.trigger()
        self.last_run_at = time.time()
        self.history.append(
            SchedulerRun(
                started_at=self.last_run_at,
                trigger=trigger,
                outcome="started" if started else "skipped: an ingest is already running",
            )
        )
        del self.history[:-_MAX_HISTORY]
        return started

    # ---------------------------------------------------------------- status
    @property
    def next_run_at(self) -> float:
        if not self.enabled or not (self.last_run_at or self.started_at):
            return 0.0
        return self._due_from() + self.interval_minutes * 60

    def status(self) -> dict:
        now = time.time()
        next_run = self.next_run_at
        return {
            "enabled": self.enabled,
            "running": self._thread is not None and self._thread.is_alive(),
            "intervalMinutes": self.interval_minutes,
            "startedAt": self.started_at,
            "lastRunAt": self.last_run_at,
            "nextRunAt": next_run,
            "secondsUntilNextRun": max(0, int(next_run - now)) if next_run else 0,
            "history": [run.to_dict() for run in reversed(self.history[-5:])],
        }
