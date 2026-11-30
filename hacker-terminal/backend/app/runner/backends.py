"""Execution backends: how a validated argv is actually launched.

DockerBackend (recommended): each run is a short-lived container with dropped
capabilities, a read-only root filesystem, no privilege escalation, memory/CPU/PID
limits, and only the job's own directory mounted read-write.

LocalBackend (development only): runs the binary directly with a scrubbed
environment, a fixed PATH, and POSIX rlimits. It is NOT a sandbox. Use it only
on a disposable VM.

In both cases argv is a list. No shell is ever involved.
"""

from __future__ import annotations

import asyncio
import os
import resource
import shutil
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.jobs.models import Job

SAFE_PATH = "/usr/local/bin:/usr/bin:/bin"


class ToolUnavailableError(RuntimeError):
    """The requested tool is not installed on this host or in this image."""


class ExecutionBackend(ABC):
    name: str

    @abstractmethod
    def out_dir(self, job: Job) -> str:
        """Where the tool should write artifacts, as seen from inside the execution environment."""

    @abstractmethod
    def build_argv(self, job: Job, tool_binary: str, tool_name: str, args: tuple[str, ...]) -> list[str]:
        """Full argv for asyncio.create_subprocess_exec. Never includes a shell."""

    @abstractmethod
    def env(self, job: Job) -> dict[str, str]:
        """Environment for the launcher process. Contains no secrets."""

    def preexec(self, job: Job) -> Callable[[], None] | None:
        return None

    async def kill(self, job: Job) -> None:  # noqa: B027 - optional hook, no-op by default
        """Extra cleanup beyond signalling the process group (for example, stopping a container)."""


@dataclass(frozen=True)
class LocalLimits:
    cpu_seconds: int
    address_space_bytes: int = 2 * 1024**3
    max_open_files: int = 512
    max_file_bytes: int = 256 * 1024**2


class LocalBackend(ExecutionBackend):
    name = "local"

    def __init__(self, limits: LocalLimits) -> None:
        self._limits = limits

    def out_dir(self, job: Job) -> str:
        return str(job.work_dir)

    def build_argv(self, job: Job, tool_binary: str, tool_name: str, args: tuple[str, ...]) -> list[str]:
        resolved = shutil.which(tool_binary, path=SAFE_PATH)
        if resolved is None:
            raise ToolUnavailableError(f"{tool_name} is not installed on this host.")
        return [resolved, *args]

    def env(self, job: Job) -> dict[str, str]:
        return {"PATH": SAFE_PATH, "LANG": "C.UTF-8", "HOME": str(job.work_dir), "TMPDIR": str(job.work_dir)}

    def preexec(self, job: Job) -> Callable[[], None]:
        limits = self._limits

        def apply() -> None:  # runs in the child process before exec
            resource.setrlimit(resource.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds))
            resource.setrlimit(resource.RLIMIT_AS, (limits.address_space_bytes, limits.address_space_bytes))
            resource.setrlimit(resource.RLIMIT_NOFILE, (limits.max_open_files, limits.max_open_files))
            resource.setrlimit(resource.RLIMIT_FSIZE, (limits.max_file_bytes, limits.max_file_bytes))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

        return apply


class DockerBackend(ExecutionBackend):
    name = "docker"

    def __init__(
        self,
        *,
        docker_binary: str,
        images: Mapping[str, str],
        network: str,
        docker_host: str | None = None,
    ) -> None:
        self._docker = docker_binary
        self._images = dict(images)
        self._network = network
        self._docker_host = docker_host

    def out_dir(self, job: Job) -> str:
        return "/out"

    def container_name(self, job: Job) -> str:
        return f"ht-{job.id}"

    def build_argv(self, job: Job, tool_binary: str, tool_name: str, args: tuple[str, ...]) -> list[str]:
        image = self._images.get(tool_name)
        if image is None:
            raise ToolUnavailableError(f"No container image configured for {tool_name}.")
        return [
            self._docker,
            "run",
            "--rm",
            "--name",
            self.container_name(job),
            "--network",
            self._network,
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--cap-drop",
            "ALL",
            "--cap-add",
            "NET_RAW",  # raw sockets for SYN scans and OS detection; nothing else
            "--security-opt",
            "no-new-privileges:true",
            "--pids-limit",
            "256",
            "--memory",
            "1g",
            "--memory-swap",
            "1g",
            "--cpus",
            "1",
            "--ulimit",
            "nofile=1024:1024",
            "--stop-timeout",
            "5",
            "--env",
            "HOME=/tmp",
            "-v",
            f"{job.work_dir.resolve()}:/out:rw",
            "--workdir",
            "/out",
            image,
            *args,
        ]

    def env(self, job: Job) -> dict[str, str]:
        env = {"PATH": SAFE_PATH, "LANG": "C.UTF-8", "HOME": str(job.work_dir)}
        if self._docker_host:
            env["DOCKER_HOST"] = self._docker_host
        return env

    async def kill(self, job: Job) -> None:
        # Killing the `docker run` client does not stop the container, so stop it by name.
        proc = await asyncio.create_subprocess_exec(
            self._docker,
            "kill",
            "--signal",
            "KILL",
            self.container_name(job),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            env=self.env(job),
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=10)
        except TimeoutError:
            proc.kill()


def default_docker_host() -> str | None:
    return os.environ.get("DOCKER_HOST") or None
