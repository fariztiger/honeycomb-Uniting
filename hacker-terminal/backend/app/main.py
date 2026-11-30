"""Application factory.

Run with:  uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app.api.deps import AppContext
from app.api.routes import protected_router, public_router
from app.api.ws import router as ws_router
from app.config import Settings, get_settings
from app.jobs.registry import JobRegistry
from app.runner.backends import (
    DockerBackend,
    ExecutionBackend,
    LocalBackend,
    LocalLimits,
    default_docker_host,
)
from app.runner.executor import JobRunner
from app.security.audit import AuditLog
from app.tools import build_registry

logger = logging.getLogger("hacker_terminal")


def _build_backend(settings: Settings) -> ExecutionBackend:
    if settings.execution_backend == "docker":
        return DockerBackend(
            docker_binary=settings.docker_binary,
            images={"nmap": settings.nmap_image},
            network=settings.docker_network,
            docker_host=default_docker_host(),
        )
    logger.warning("HT_EXECUTION_BACKEND=local: tools run on the host. Use only on a disposable VM.")
    return LocalBackend(LocalLimits(cpu_seconds=settings.job_timeout_seconds + 60))


def create_app(
    settings: Settings | None = None,
    *,
    backend: ExecutionBackend | None = None,
    nmap_binary: str = "nmap",
) -> FastAPI:
    settings = settings or get_settings()
    backend = backend or _build_backend(settings)
    denied = tuple(ipaddress.ip_network(net, strict=False) for net in settings.denied_networks)
    audit = AuditLog(settings.audit_log_path)

    ctx = AppContext(
        settings=settings,
        tools=dict(build_registry(nmap_binary=nmap_binary)),
        jobs=JobRegistry(settings.jobs_dir, max_output_bytes=settings.max_output_bytes),
        runner=JobRunner(
            backend=backend,
            audit=audit,
            max_concurrent=settings.max_concurrent_jobs,
            timeout_seconds=settings.job_timeout_seconds,
        ),
        audit=audit,
        denied_networks=denied,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.jobs_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        yield
        await ctx.runner.stop_all()

    app = FastAPI(
        title="Hacker Terminal API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,  # no interactive docs exposed by default
        redoc_url=None,
        openapi_url=None,
    )
    app.state.ctx = ctx
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.include_router(public_router)
    app.include_router(protected_router)
    app.include_router(ws_router)
    return app
