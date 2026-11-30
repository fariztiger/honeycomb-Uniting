"""Job registry: creates jobs, tracks background tasks, and bounds memory use."""

from __future__ import annotations

import asyncio
import os
import shutil
from collections import OrderedDict
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

from app.jobs.models import Job, JobStatus

MAX_RETAINED_JOBS = 200


class JobRegistry:
    def __init__(self, jobs_dir: Path, *, max_output_bytes: int, max_retained: int = MAX_RETAINED_JOBS) -> None:
        self._jobs_dir = jobs_dir
        self._max_output_bytes = max_output_bytes
        self._max_retained = max_retained
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._tasks: set[asyncio.Task[Any]] = set()

    @property
    def jobs_dir(self) -> Path:
        return self._jobs_dir

    def create(self, **fields: Any) -> Job:
        """Create a job with a private (0700) working directory under jobs_dir."""
        job_id = os.urandom(16).hex()
        work_dir = self._jobs_dir / job_id
        work_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
        job = Job(job_id=job_id, work_dir=work_dir, max_output_bytes=self._max_output_bytes, **fields)
        self._jobs[job.id] = job
        self._prune()
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def discard(self, job_id: str) -> None:
        """Forget a job that was never started (for example, when the audit write failed)."""
        job = self._jobs.pop(job_id, None)
        if job is not None:
            shutil.rmtree(job.work_dir, ignore_errors=True)

    def recent(self, limit: int = 100) -> list[Job]:
        return list(reversed(list(self._jobs.values())))[:limit]

    def active(self) -> list[Job]:
        return [job for job in self._jobs.values() if not job.status.terminal]

    def active_count(self) -> int:
        return sum(1 for job in self._jobs.values() if job.status in (JobStatus.QUEUED, JobStatus.RUNNING))

    def spawn(self, coro: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(coro)
        self._tasks.add(task)  # hold a strong reference so the task is not garbage-collected
        task.add_done_callback(self._tasks.discard)
        return task

    def _prune(self) -> None:
        if len(self._jobs) <= self._max_retained:
            return
        for job_id in list(self._jobs):
            if len(self._jobs) <= self._max_retained:
                break
            if self._jobs[job_id].status.terminal:
                del self._jobs[job_id]
