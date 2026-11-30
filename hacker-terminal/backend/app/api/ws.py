"""WebSocket endpoint that streams a job's output live.

Protocol (JSON text frames):
  client -> server   {"type": "auth", "token": "<API token>"}   must be the first message, within 10 s
  client -> server   {"type": "cancel"}                          stop the job
  server -> client   status | output | notice | exit | summary | end | error

The token is sent in a message, not in the URL, so it does not appear in
proxy or access logs. The Origin header is checked against the allowlist to
block cross-site WebSocket hijacking from other sites a user might visit.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.api.deps import AppContext, verify_token
from app.jobs.models import STOP_CANCELLED, Job, Subscriber

AUTH_TIMEOUT_SECONDS = 10
_JOB_ID = re.compile(r"[0-9a-f]{32}")

router = APIRouter()


def _origin_allowed(websocket: WebSocket, ctx: AppContext) -> bool:
    origin = websocket.headers.get("origin")
    # Non-browser clients send no Origin. They still need the token.
    return origin is None or origin in ctx.settings.allowed_origins


async def _safe_send(websocket: WebSocket, event: dict[str, Any]) -> bool:
    try:
        await websocket.send_json(event)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _authenticate(websocket: WebSocket, ctx: AppContext) -> bool:
    try:
        message = await asyncio.wait_for(websocket.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
    except (TimeoutError, WebSocketDisconnect, ValueError):
        return False
    if not isinstance(message, dict) or message.get("type") != "auth":
        return False
    token = message.get("token")
    return isinstance(token, str) and verify_token(token, ctx.settings.api_token)


async def _control_loop(websocket: WebSocket, job: Job, ctx: AppContext) -> None:
    """Read client control messages until the socket closes."""
    try:
        while True:
            message = await websocket.receive_json()
            if isinstance(message, dict) and message.get("type") == "cancel":
                await ctx.runner.request_stop(job, STOP_CANCELLED)
    except (WebSocketDisconnect, ValueError, RuntimeError):
        return


async def _relay(websocket: WebSocket, job: Job, subscriber: Subscriber, ctx: AppContext) -> None:
    reader = asyncio.ensure_future(_control_loop(websocket, job, ctx))
    getter = asyncio.ensure_future(subscriber.queue.get())
    try:
        while True:
            done, _ = await asyncio.wait({getter, reader}, return_when=asyncio.FIRST_COMPLETED)
            if getter not in done:
                return  # the client went away
            event = getter.result()
            if Job.is_overflow(event):
                await websocket.close(code=status.WS_1013_TRY_AGAIN_LATER, reason="Client too slow")
                return
            if not await _safe_send(websocket, event):
                return
            if event.get("type") == "end":
                await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)
                return
            getter = asyncio.ensure_future(subscriber.queue.get())
    finally:
        getter.cancel()
        reader.cancel()


@router.websocket("/ws/jobs/{job_id}")
async def job_stream(websocket: WebSocket, job_id: str) -> None:
    ctx: AppContext = websocket.app.state.ctx
    if not _origin_allowed(websocket, ctx) or not _JOB_ID.fullmatch(job_id):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    if not await _authenticate(websocket, ctx):
        await _safe_send(websocket, {"type": "error", "message": "Authentication failed."})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    job = ctx.jobs.get(job_id)
    if job is None:
        await _safe_send(websocket, {"type": "error", "message": "Job not found."})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Replay history and subscribe atomically (no await between the two). Clients joining late miss nothing.
    history, subscriber = job.subscribe()
    try:
        for event in history:
            if not await _safe_send(websocket, event):
                return
        if subscriber is None:
            await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)
            return
        await _relay(websocket, job, subscriber, ctx)
    finally:
        if subscriber is not None:
            job.unsubscribe(subscriber)
