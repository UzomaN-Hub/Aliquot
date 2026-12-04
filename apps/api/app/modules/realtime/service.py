"""Live updates for the browser (decision 036): a ticket, then a stream.

The browser asks for a ticket through the normal, signed-in API, then opens an
EventSource straight to the API with it. The stream carries only "something changed
in section X" notes; the page refetches through the permission-checked API.
"""

import asyncio
import json
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any
from uuid import UUID

from app.core import realtime
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import AccessClaims
from app.modules.auth import service as auth

HEARTBEAT_SECONDS = 15  # keeps proxies from closing a quiet connection
RECHECK_SECONDS = 30  # signed out, deactivated or lab suspended: the stream ends
MAX_STREAM_SECONDS = 30 * 60  # the browser simply reconnects with a new ticket


def live_off() -> AppError:
    return AppError(503, "live_updates_off", "Live updates are off. The page refreshes itself.")


def ticket_invalid() -> AppError:
    return AppError(401, "ticket_invalid", "This live-update ticket has expired or was used.")


async def ticket(claims: AccessClaims, request_base_url: str) -> dict[str, Any]:
    """A single-use, 60-second pass for this person's sections."""
    payload = {
        "user_id": str(claims.user_id),
        "lab_id": str(claims.lab_id),
        "session_id": str(claims.session_id),
        "roles": list(claims.roles),
        "sections": list(claims.sections),
    }
    try:
        token = await realtime.issue_ticket(payload)
    except realtime.RealtimeUnavailable as error:
        raise live_off() from error
    base = (get_settings().public_api_url or request_base_url).rstrip("/")
    return {
        "stream_url": f"{base}/v1/realtime/stream?ticket={token}",
        "expires_in": realtime.TICKET_SECONDS,
    }


async def open_stream(token: str) -> AccessClaims:
    try:
        payload = await realtime.redeem_ticket(token)
    except realtime.RealtimeUnavailable as error:
        raise live_off() from error
    if payload is None:
        raise ticket_invalid()
    claims = AccessClaims(
        user_id=UUID(payload["user_id"]),
        lab_id=UUID(payload["lab_id"]),
        session_id=UUID(payload["session_id"]),
        roles=tuple(payload["roles"]),
        sections=tuple(payload["sections"]),
    )
    await auth.require_live_session(claims, record_activity=False)
    return claims


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def events(
    claims: AccessClaims, disconnected: Callable[[], Awaitable[bool]]
) -> AsyncGenerator[str]:
    """Server-Sent Events for the person's sections until they leave, their session
    ends, or half an hour passes."""
    channels = [realtime.channel(claims.lab_id, section) for section in claims.sections]
    started = last_check = last_sent = time.monotonic()
    yield _sse("ready", {"sections": list(claims.sections)})
    if not channels:
        return
    async with realtime.listen(channels) as pubsub:
        while not await disconnected():
            # Wait at most a second, so a closed tab is noticed quickly.
            message = await pubsub.get_message(timeout=1.0)
            now = time.monotonic()
            if message is not None and message.get("type") == "message":
                yield _sse("change", json.loads(message["data"]))
                last_sent = now
            elif now - last_sent >= HEARTBEAT_SECONDS:
                yield ": still here\n\n"  # a comment line: browsers ignore it
                last_sent = now
            if now - started > MAX_STREAM_SECONDS:
                return
            if now - last_check > RECHECK_SECONDS:
                last_check = now
                try:
                    await auth.require_live_session(claims, record_activity=False)
                except AppError:
                    yield _sse("ended", {})
                    return
            await asyncio.sleep(0)
