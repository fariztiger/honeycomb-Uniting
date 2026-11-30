"""Application context and authentication dependencies."""

from __future__ import annotations

import hmac
import ipaddress
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings
from app.jobs.registry import JobRegistry
from app.runner.executor import JobRunner
from app.security.audit import AuditLog
from app.tools.base import ToolSpec


@dataclass
class AppContext:
    settings: Settings
    tools: dict[str, ToolSpec]
    jobs: JobRegistry
    runner: JobRunner
    audit: AuditLog
    denied_networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


def verify_token(candidate: str, expected: str) -> bool:
    # Constant-time comparison to avoid leaking the token through timing.
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


async def require_token(request: Request, ctx: AppContext = Depends(get_ctx)) -> None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token or not verify_token(token.strip(), ctx.settings.api_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
