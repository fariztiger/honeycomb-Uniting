"""Job executor: launches a tool, streams its output, and enforces limits.

Guarantees:
  * argv is a list passed to exec. There is no shell and no string interpolation.
  * Every job runs in its own session (new process group). Stop/timeout signals the whole group.
  * Wall-clock timeout, output byte cap, and bounded concurrency.
  * Target-controlled output is sanitised before it reaches subscribers or output.log.
  * Each job reaches exactly one terminal state, and that state is audited once.
"""

from __future__ import annotations

import asyncio
import codecs
import logging
import os
import signal
from typing import IO, Any

from app.jobs.models import (
    STOP_CANCELLED,
    STOP_OUTPUT_LIMIT,
    STOP_TIMEOUT,
    Job,
    JobStatus,
)
from app.runner.backends import ExecutionBackend, ToolUnavailableError
from app.security.audit import AuditLog
from app.security.sanitize import to_terminal_text
from app.tools.base import CommandPlan, ToolSpec

logger = logging.getLogger("hacker_terminal.runner")

KILL_GRACE_SECONDS = 5
DRAIN_TIMEOUT_SECONDS = 10
READ_CHUNK = 4096
OUTPUT_LOG_NAME = "output.log"


def _signal_group(proc: asyncio.subprocess.Process, sig: signal.Signals) -> None:
    try:
        os.killpg(proc.pid, sig)  # pgid == pid because the job runs with start_new_session=True
    except ProcessLookupError:
        pass


class JobRunner:
    def __init__(
        self,
        *,
        backend: ExecutionBackend,
        audit: AuditLog,
        max_concurrent: int,
        timeout_seconds: int,
    ) -> None:
        self._backend = backend
        self._audit = audit
        self._slots = asyncio.Semaphore(max_concurrent)
        self._timeout = timeout_seconds
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._background: set[asyncio.Task[Any]] = set()

    @property
    def backend(self) -> ExecutionBackend:
        return self._backend

    # ------------------------------------------------------------ public API
    async def run(self, job: Job, tool: ToolSpec, plan: CommandPlan) -> None:
        try:
            async with self._slots:
                if job.status.terminal:  # cancelled while waiting for a slot
                    return
                await self._execute(job, tool, plan)
        except Exception:
            logger.exception("job %s crashed", job.id)
            self._finalize(job, JobStatus.FAILED, reason="internal_error")

    async def request_stop(self, job: Job, reason: str) -> None:
        """Stop a job. Safe to call repeatedly; the first reason wins."""
        if job.status.terminal:
            return
        if job.status is JobStatus.QUEUED:
            self._finalize(job, JobStatus.CANCELLED, reason=reason)
            return
        if job.stop_reason is None:
            job.stop_reason = reason
            job.notice(f"Stopping: {reason.replace('_', ' ')}", "warn")
        proc = self._procs.get(job.id)
        if proc is None or proc.returncode is not None:
            return
        try:
            await self._backend.kill(job)
        except Exception:
            logger.exception("backend kill failed for job %s", job.id)
        _signal_group(proc, signal.SIGTERM)
        self._spawn(self._force_kill_later(job.id, proc))

    async def stop_all(self) -> None:
        """Called on application shutdown so no tool keeps running unattended."""
        running = [p for p in self._procs.values() if p.returncode is None]
        for proc in running:
            _signal_group(proc, signal.SIGKILL)
        await asyncio.gather(*(self._reap(p) for p in running))

    # --------------------------------------------------------------- helpers
    async def _execute(self, job: Job, tool: ToolSpec, plan: CommandPlan) -> None:
        try:
            argv = self._backend.build_argv(job, tool.binary, tool.name, plan.args)
        except ToolUnavailableError as exc:
            job.notice(str(exc), "error")
            self._finalize(job, JobStatus.FAILED, reason="tool_unavailable")
            return

        job.mark_started(argv)
        log_fd = os.open(job.work_dir / OUTPUT_LOG_NAME, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(log_fd, "w", encoding="utf-8", errors="replace") as log:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(job.work_dir),
                    env=self._backend.env(job),
                    start_new_session=True,
                    preexec_fn=self._backend.preexec(job),
                )
            except OSError:
                # Do not echo exception details. They can contain host paths.
                job.notice("The execution backend could not start the tool.", "error")
                self._finalize(job, JobStatus.FAILED, reason="launch_failed")
                return

            self._procs[job.id] = proc
            pumps = [
                asyncio.create_task(self._pump(job, proc.stdout, "stdout", log)),
                asyncio.create_task(self._pump(job, proc.stderr, "stderr", log)),
            ]
            try:
                try:
                    await asyncio.wait_for(proc.wait(), timeout=self._timeout)
                except TimeoutError:
                    await self.request_stop(job, STOP_TIMEOUT)
                    await self._wait_exit(proc)
                _, pending = await asyncio.wait(pumps, timeout=DRAIN_TIMEOUT_SECONDS)
                for task in pending:  # a stray grandchild held the pipe open. Give up on draining it.
                    task.cancel()
            finally:
                self._procs.pop(job.id, None)
                if proc.returncode is None:  # cancelled while waiting. Make sure nothing is left behind.
                    _signal_group(proc, signal.SIGKILL)

        status, reason = self._resolve_outcome(job, proc.returncode)
        summary = self._summarize(tool, job)
        self._finalize(job, status, exit_code=proc.returncode, reason=reason, summary=summary)

    @staticmethod
    def _resolve_outcome(job: Job, returncode: int | None) -> tuple[JobStatus, str | None]:
        if job.stop_reason == STOP_TIMEOUT:
            return JobStatus.TIMED_OUT, STOP_TIMEOUT
        if job.stop_reason == STOP_CANCELLED:
            return JobStatus.CANCELLED, STOP_CANCELLED
        if job.stop_reason == STOP_OUTPUT_LIMIT:
            return JobStatus.FAILED, STOP_OUTPUT_LIMIT
        return (JobStatus.SUCCEEDED if returncode == 0 else JobStatus.FAILED), None

    async def _pump(self, job: Job, stream: asyncio.StreamReader | None, name: str, log: IO[str]) -> None:
        """Read one pipe until EOF.

        The pipe is always drained to EOF, even after output stops being recorded. CPython's
        Process.wait() only returns once both pipes are closed, so stopping reads early would hang the job.
        """
        if stream is None:
            return
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        accepting = True
        while True:
            chunk = await stream.read(READ_CHUNK)
            if not chunk:
                break
            if accepting:
                accepting = self._emit(job, name, decoder.decode(chunk), len(chunk), log)
        if accepting:
            tail = decoder.decode(b"", final=True)
            if tail:
                self._emit(job, name, tail, 0, log)

    def _emit(self, job: Job, stream: str, raw_text: str, raw_bytes: int, log: IO[str]) -> bool:
        """Record one chunk. Returns False once the output budget is exhausted (and triggers a stop)."""
        text = to_terminal_text(raw_text)
        if not text:
            return True
        if job.write_output(stream, text, raw_bytes):
            log.write(text)
            return True
        job.notice("Output limit reached. Stopping the tool.", "warn")
        self._spawn(self.request_stop(job, STOP_OUTPUT_LIMIT))
        return False

    async def _wait_exit(self, proc: asyncio.subprocess.Process) -> None:
        """Wait for the process after a stop. Escalate to SIGKILL if it does not exit in time."""
        try:
            await asyncio.wait_for(proc.wait(), timeout=KILL_GRACE_SECONDS + DRAIN_TIMEOUT_SECONDS)
        except TimeoutError:
            _signal_group(proc, signal.SIGKILL)
            await self._reap(proc)

    @staticmethod
    async def _reap(proc: asyncio.subprocess.Process) -> None:
        try:
            await asyncio.wait_for(proc.wait(), timeout=DRAIN_TIMEOUT_SECONDS)
        except TimeoutError:
            logger.error("process %s did not exit after SIGKILL", proc.pid)

    async def _force_kill_later(self, job_id: str, proc: asyncio.subprocess.Process) -> None:
        await asyncio.sleep(KILL_GRACE_SECONDS)
        if proc.returncode is None:
            logger.warning("job %s ignored SIGTERM; sending SIGKILL", job_id)
            _signal_group(proc, signal.SIGKILL)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    @staticmethod
    def _summarize(tool: ToolSpec, job: Job) -> dict[str, Any] | None:
        try:
            return tool.summarize(job.work_dir)
        except Exception:
            logger.exception("summary failed for job %s", job.id)
            return {"error": "Summary could not be generated."}

    def _finalize(
        self,
        job: Job,
        status: JobStatus,
        *,
        exit_code: int | None = None,
        reason: str | None = None,
        summary: dict[str, Any] | None = None,
    ) -> None:
        """Single exit point for every job. Ensures one terminal transition and one audit entry."""
        if job.status.terminal:
            return
        job.finish(status, exit_code=exit_code, reason=reason, summary=summary)
        try:
            self._audit.record(
                "job_finished",
                job_id=job.id,
                tool=job.tool,
                profile=job.profile,
                target=job.target,
                status=status.value,
                exit_code=exit_code,
                reason=reason,
                started_at=job.started_at.isoformat() if job.started_at else None,
                finished_at=job.finished_at.isoformat() if job.finished_at else None,
            )
        except OSError:
            pass  # already logged by AuditLog. Do not turn a finished job into a crash.
