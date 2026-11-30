"""REST endpoints. Everything except /api/health requires the bearer token."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from app.api.deps import AppContext, get_ctx, require_token
from app.jobs.models import STOP_CANCELLED
from app.schemas import JobCreate
from app.security.policy import PolicyError, authorize_target
from app.security.targets import TargetError
from app.tools.base import ToolInputError

JOB_ID = Path(pattern=r"^[0-9a-f]{32}$")

public_router = APIRouter(prefix="/api")
protected_router = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


@public_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@protected_router.get("/tools")
async def list_tools(ctx: AppContext = Depends(get_ctx)) -> list[dict[str, Any]]:
    return [tool.describe() for tool in ctx.tools.values()]


@protected_router.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
async def create_job(
    body: JobCreate,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, Any]:
    client = request.client.host if request.client else None
    tool = ctx.tools.get(body.tool)
    if tool is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown tool.")
    if ctx.jobs.active_count() >= ctx.settings.max_queued_jobs:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many active jobs. Wait for one to finish.")

    try:
        target = await authorize_target(
            body.target,
            body.scope,
            max_cidr_hosts=ctx.settings.max_cidr_hosts,
            denied_networks=ctx.denied_networks,
        )
        tool.validate(target, body.profile)
    except TargetError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ToolInputError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except PolicyError as exc:
        ctx.audit.record(
            "job_rejected",
            tool=body.tool,
            profile=body.profile,
            target=body.target[:200],
            reason=str(exc),
            operator=body.operator,
            engagement_id=body.engagement_id,
            client=client,
        )
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None

    job = ctx.jobs.create(
        tool=tool.name,
        profile=body.profile,
        target=target.canonical,
        target_kind=target.kind.value,
        operator=body.operator,
        engagement_id=body.engagement_id,
    )
    plan = tool.plan(target, body.profile, ctx.runner.backend.out_dir(job))
    try:
        ctx.audit.record(
            "job_created",
            job_id=job.id,
            tool=tool.name,
            profile=body.profile,
            target=target.canonical,
            target_kind=target.kind.value,
            scope=list(body.scope),
            operator=body.operator,
            engagement_id=body.engagement_id,
            client=client,
            argv=list(plan.args),
        )
    except OSError:
        ctx.jobs.discard(job.id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Audit log unavailable. Job not started.") from None

    ctx.jobs.spawn(ctx.runner.run(job, tool, plan))
    return job.to_public()


@protected_router.get("/jobs")
async def list_jobs(ctx: AppContext = Depends(get_ctx)) -> list[dict[str, Any]]:
    return [job.to_public(include_output_summary=False) for job in ctx.jobs.recent()]


@protected_router.get("/jobs/{job_id}")
async def get_job(job_id: str = JOB_ID, ctx: AppContext = Depends(get_ctx)) -> dict[str, Any]:
    job = ctx.jobs.get(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    return job.to_public()


@protected_router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str = JOB_ID, ctx: AppContext = Depends(get_ctx)) -> dict[str, Any]:
    job = ctx.jobs.get(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")
    await ctx.runner.request_stop(job, STOP_CANCELLED)
    return job.to_public()
