"""Live updates over Redis (ARCHITECTURE.md "Live updates", decision 036).

Three small jobs, all through Redis:
- **publish**: after a sample changes, tell anyone watching that lab's section. The
  message names the change and the sample's id only, never patient details; the
  browser then refetches its worklist through the normal, permission-checked API.
- **tickets**: a single-use pass (60 s) that lets a browser open the live stream
  straight to the API. EventSource can't send an Authorization header, so the ticket
  rides in the URL; it's stored hashed and deleted the moment it's used.
- **listen**: one Redis subscription per open stream, to that lab's channels only.

If Redis isn't configured or doesn't answer, publishing quietly does nothing and
tickets raise `RealtimeUnavailable`: the browser then refreshes every 30 s instead.
Nothing that matters is ever lost, because the database stays the source of truth.
"""

import hashlib
import json
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

from app.core.config import get_settings

log = logging.getLogger(__name__)

TICKET_SECONDS = 60
_TIMEOUT_SECONDS = 0.5
_client: Redis | None = None


class RealtimeUnavailable(Exception):
    """No Redis: live updates are off, and browsers fall back to refreshing."""


def _redis() -> Redis:
    global _client
    url = get_settings().redis_url
    if url is None:
        raise RealtimeUnavailable
    if _client is None:
        _client = Redis.from_url(
            url, socket_connect_timeout=_TIMEOUT_SECONDS, socket_timeout=_TIMEOUT_SECONDS
        )
    return _client


def reset_for_tests() -> None:
    global _client
    _client = None


def channel(lab_id: UUID, section: str) -> str:
    """One channel per lab and section: a lab only ever hears its own news."""
    return f"aliquot:live:{lab_id}:{section}"


async def publish(lab_id: UUID, section: str, event: dict[str, Any]) -> None:
    """Best effort, after the change is committed. A missed message costs only a
    delay (the 30 s refresh catches up), so a Redis hiccup never fails the request."""
    try:
        await _redis().publish(channel(lab_id, section), json.dumps(event))
    except Exception as error:  # noqa: BLE001  # whatever goes wrong, the change is saved
        log.info("Live update not sent (%s)", type(error).__name__)


def _ticket_key(token: str) -> str:
    return "aliquot:ticket:" + hashlib.sha256(token.encode()).hexdigest()


async def issue_ticket(payload: dict[str, Any]) -> str:
    token = secrets.token_urlsafe(32)
    try:
        await _redis().set(_ticket_key(token), json.dumps(payload), ex=TICKET_SECONDS)
    except (RedisError, OSError) as error:
        raise RealtimeUnavailable from error
    return token


async def redeem_ticket(token: str) -> dict[str, Any] | None:
    """The ticket's payload, once. GETDEL reads and deletes in one step, so two
    streams can never share a ticket."""
    try:
        raw = await _redis().getdel(_ticket_key(token))
    except (RedisError, OSError) as error:
        raise RealtimeUnavailable from error
    if raw is None:
        return None
    payload: dict[str, Any] = json.loads(raw)
    return payload


@asynccontextmanager
async def listen(channels: list[str]) -> AsyncIterator[PubSub]:
    """A subscription of its own (it holds a connection while the stream is open).
    No read timeout: the stream waits for messages with its own heartbeat."""
    url = get_settings().redis_url
    if url is None:
        raise RealtimeUnavailable
    client = Redis.from_url(url, socket_connect_timeout=_TIMEOUT_SECONDS)
    pubsub = client.pubsub(ignore_subscribe_messages=True)
    try:
        await pubsub.subscribe(*channels)
        yield pubsub
    finally:
        await pubsub.aclose()
        await client.aclose()
