"""In-memory job model with a bounded replay buffer and slow-consumer protection.

Events are plain dicts sent to clients as JSON:
    status   {status}
    output   {stream, data}      stdout/stderr text, already sanitised
    notice   {level, message}
    exit     {status, exit_code, reason}
    summary  {data}
    end      {}                  always the final event
"""

from __future__ import annotations

import asyncio
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

SUBSCRIBER_QUEUE_SIZE = 1000
DEFAULT_HISTORY_BYTES = 2_000_000
_OVERFLOW: dict[str, Any] = {"type": "overflow"}  # sentinel: the subscriber fell behind and was dropped


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"

    @property
    def terminal(self) -> bool:
        return self not in (JobStatus.QUEUED, JobStatus.RUNNING)


# Why a job was stopped by us (not by the tool exiting on its own).
STOP_TIMEOUT = "timeout"
STOP_CANCELLED = "cancelled"
STOP_OUTPUT_LIMIT = "output_limit_exceeded"


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(eq=False)
class Subscriber:
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_SIZE))


class Job:
    def __init__(
        self,
        *,
        tool: str,
        profile: str,
        target: str,
        target_kind: str,
        work_dir: Path,
        operator: str,
        engagement_id: str | None,
        max_output_bytes: int,
        max_history_bytes: int = DEFAULT_HISTORY_BYTES,
        job_id: str | None = None,
    ) -> None:
        self.id = job_id or uuid.uuid4().hex
        self.tool = tool
        self.profile = profile
        self.target = target
        self.target_kind = target_kind
        self.work_dir = work_dir
        self.operator = operator
        self.engagement_id = engagement_id
        self.created_at = utcnow()
        self.started_at: datetime | None = None
        self.finished_at: datetime | None = None
        self.status = JobStatus.QUEUED
        self.exit_code: int | None = None
        self.reason: str | None = None
        self.summary: dict[str, Any] | None = None
        self.command: list[str] = []  # display-only copy of argv (no secrets in it)
        self.stop_reason: str | None = None

        self._max_output_bytes = max_output_bytes
        self._max_history_bytes = max_history_bytes
        self._output_bytes = 0
        self._history: deque[dict[str, Any]] = deque()
        self._history_bytes = 0
        self._history_truncated = False
        self._subscribers: set[Subscriber] = set()
        self._closed = False

    # ------------------------------------------------------------------ state
    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def accepting_output(self) -> bool:
        return not self._closed and not self.status.terminal

    def mark_started(self, command: list[str]) -> None:
        self.started_at = utcnow()
        self.command = command
        self.set_status(JobStatus.RUNNING)

    def set_status(self, status: JobStatus) -> None:
        self.status = status
        self.emit({"type": "status", "status": status.value})

    def write_output(self, stream: str, text: str, raw_bytes: int) -> bool:
        """Append sanitised output. Returns False if the output budget is exhausted."""
        if not self.accepting_output or not text:
            return True
        self._output_bytes += raw_bytes
        if self._output_bytes > self._max_output_bytes:
            return False
        self.emit({"type": "output", "stream": stream, "data": text})
        return True

    def notice(self, message: str, level: str = "info") -> None:
        self.emit({"type": "notice", "level": level, "message": message})

    def finish(
        self,
        status: JobStatus,
        *,
        exit_code: int | None = None,
        reason: str | None = None,
        summary: dict[str, Any] | None = None,
    ) -> None:
        if self.status.terminal:
            return
        self.status = status
        self.exit_code = exit_code
        self.reason = reason
        self.summary = summary
        self.finished_at = utcnow()
        self.emit({"type": "exit", "status": status.value, "exit_code": exit_code, "reason": reason})
        if summary is not None:
            self.emit({"type": "summary", "data": summary})
        self.emit({"type": "end"})
        self._closed = True

    # ----------------------------------------------------------- fan-out API
    def subscribe(self) -> tuple[list[dict[str, Any]], Subscriber | None]:
        """Return the replay history and a live subscriber (None if the job already ended).

        Runs synchronously on the event loop, so no event can be missed or duplicated between the two.
        """
        history = list(self._history)
        if self._history_truncated:
            history.insert(0, {"type": "notice", "level": "warn", "message": "Earlier output was discarded."})
        if self._closed:
            return history, None
        subscriber = Subscriber()
        self._subscribers.add(subscriber)
        return history, subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        self._subscribers.discard(subscriber)

    def emit(self, event: dict[str, Any]) -> None:
        if self._closed:
            return
        self._remember(event)
        for subscriber in list(self._subscribers):
            try:
                subscriber.queue.put_nowait(event)
            except asyncio.QueueFull:
                # Drop this consumer rather than block the tool. It sees the overflow sentinel and closes.
                self._drop_slow(subscriber)
        if event.get("type") == "end":
            self._subscribers.clear()

    def _remember(self, event: dict[str, Any]) -> None:
        size = len(event.get("data", "")) + 64
        self._history.append(event)
        self._history_bytes += size
        while self._history_bytes > self._max_history_bytes and self._history:
            dropped = self._history.popleft()
            self._history_bytes -= len(dropped.get("data", "")) + 64
            self._history_truncated = True

    def _drop_slow(self, subscriber: Subscriber) -> None:
        self._subscribers.discard(subscriber)
        queue = subscriber.queue
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(_OVERFLOW)

    @staticmethod
    def is_overflow(event: dict[str, Any]) -> bool:
        return event is _OVERFLOW

    # --------------------------------------------------------------- output
    def to_public(self, *, include_output_summary: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "tool": self.tool,
            "profile": self.profile,
            "target": self.target,
            "target_kind": self.target_kind,
            "status": self.status.value,
            "operator": self.operator,
            "engagement_id": self.engagement_id,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "exit_code": self.exit_code,
            "reason": self.reason,
            "command": self.command,
        }
        if include_output_summary:
            data["summary"] = self.summary
        return data
