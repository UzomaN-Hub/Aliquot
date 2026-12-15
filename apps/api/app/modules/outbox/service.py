"""The outbox (ARCHITECTURE.md §10, decision 040).

A module that wants something done after its change commits (a PDF made, a message
sent) calls `emit` INSIDE its own transaction. The event commits with the change or
not at all, so nothing is sent for a change that rolled back, and nothing is lost if
the process dies right after the commit.

The worker then:
1. `claim_due`: finds waiting events across labs and leases them (5 minutes).
2. `process`: handles one event inside its lab's transaction, under RLS, and marks it
   done in that same transaction. A failure is retried after 30 s, 2 min and 8 min,
   then the event is marked failed and shown to the lab.

`nudge` wakes the worker straight after a commit. If it's lost (Redis down), Beat's
30-second sweep finds the event anyway.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import jobs
from app.core.config import get_settings
from app.core.db import lab_transaction, transaction
from app.modules.outbox import repository
from app.modules.outbox.repository import Due as Due

log = logging.getLogger(__name__)

# Every event type, and the queue its work runs on. A new event is added here first;
# the worker's handler table must cover every key (checked by a test).
QUEUES: Final[dict[str, str]] = {
    "results.released": jobs.DEFAULT,
    "results.amended": jobs.DEFAULT,
    # A microbiology preliminary report while the culture grows (decision 059).
    "micro.preliminary": jobs.DEFAULT,
    # The Manager's lab statement (decision 060).
    "statement.requested": jobs.DEFAULT,
    # Critical alerts: never queued behind PDFs (decision 045).
    "alerts.raised": jobs.CRITICAL,
    "alerts.escalated": jobs.CRITICAL,
}

MAX_ATTEMPTS: Final = 4  # the first try plus 3 retries
LEASE_SECONDS: Final = 300
_BACKOFF_SECONDS: Final = 30  # times 4 per attempt: 30 s, 2 min, 8 min


@dataclass(frozen=True)
class Event:
    id: UUID
    lab_id: UUID
    event_type: str
    payload: dict[str, Any]
    attempts: int  # tries before this one


Handler = Callable[[AsyncSession, Event], Awaitable[None]]


class EventError(Exception):
    """A failure whose message is safe to keep on the event: no names, numbers or
    values, ever. Any other exception is kept by its class name only."""


def queue_for(event_type: str) -> str:
    return QUEUES[event_type]


# ── Writing events (any module, inside its own transaction) ──────────────
async def emit(
    session: AsyncSession, lab_id: UUID, event_type: str, payload: dict[str, str]
) -> None:
    """Record that `event_type` happened. The payload carries ids only (strings): the
    handler reads anything else fresh, under the lab's RLS, when it runs."""
    if event_type not in QUEUES:
        raise ValueError(f"Unknown outbox event type: {event_type}")
    await repository.add(session, lab_id, event_type, payload)


async def nudge() -> None:
    """Wake the worker after a commit. Best effort: Beat's sweep is the safety net."""
    try:
        await asyncio.to_thread(_send_relay)
    except Exception:  # noqa: BLE001 - a lost nudge only delays the event by one sweep
        log.warning("Outbox nudge not sent; the next sweep will pick the event up.")


def _send_relay() -> None:
    settings = get_settings()
    if settings.redis_url is None or settings.environment == "test":
        return
    # Expires with the next sweep: without a worker (staging today) nudges don't pile up.
    jobs.get_celery().send_task(
        jobs.RELAY_TASK, queue=jobs.CRITICAL, retry=False, expires=jobs.SWEEP_SECONDS
    )


# ── Carrying events out (the worker) ─────────────────────────────────────
async def claim_due(limit: int = 100, lease_seconds: int = LEASE_SECONDS) -> list[Due]:
    async with transaction() as session:
        return await repository.claim_due(session, limit, lease_seconds)


async def process(event_id: UUID, lab_id: UUID, handle: Handler) -> str:
    """Handle one event. Returns "done", "skipped" (already handled, or another worker
    has it), "retry" or "failed". Safe to call twice for the same event."""
    try:
        async with lab_transaction(lab_id) as session:
            row = await repository.lock_waiting(session, event_id)
            if row is None:
                return "skipped"
            event = Event(
                id=row.id,
                lab_id=row.lab_id,
                event_type=row.event_type,
                payload=dict(row.payload),
                attempts=row.attempts,
            )
            await handle(session, event)
            row.attempts += 1
            row.processed_at = datetime.now(UTC)
            row.last_error = None
        return "done"
    except Exception as error:  # noqa: BLE001 - every failure is recorded and retried
        return await _record_failure(event_id, lab_id, error)


async def _record_failure(event_id: UUID, lab_id: UUID, error: Exception) -> str:
    # The handler's transaction rolled back (its changes with it); record the try in a
    # fresh one. Logged by class name only: the message might hold patient data.
    reason = (
        f"{type(error).__name__}: {error}"
        if isinstance(error, EventError)
        else (type(error).__name__)
    )
    log.warning("Outbox event %s failed (%s).", event_id, type(error).__name__)
    async with lab_transaction(lab_id) as session:
        row = await repository.lock_waiting(session, event_id)
        if row is None:
            return "skipped"
        row.attempts += 1
        row.last_error = reason[:300]
        now = datetime.now(UTC)
        if row.attempts >= MAX_ATTEMPTS:
            row.failed_at = now
            return "failed"
        row.available_at = now + timedelta(seconds=_BACKOFF_SECONDS * 4 ** (row.attempts - 1))
        return "retry"


async def sample_jobs(session: AsyncSession, sample_id: UUID) -> tuple[bool, bool]:
    """For a sample's screens, inside the caller's lab transaction: is work still
    waiting for it, and did any of it fail for good?"""
    return await repository.sample_jobs(session, str(sample_id))


# ── Housekeeping (decision 063) ──────────────────────────────────────────
KEEP_DAYS: Final = 30


async def housekeeping(keep_days: int = KEEP_DAYS) -> dict[str, int]:
    """Daily: delete idempotency keys and finished jobs older than `keep_days`. Neither
    is a clinical record: a key only needs to outlive a client's retries, a finished
    job only an investigation. Failed jobs stay (the console counts them)."""
    async with transaction() as session:
        keys, jobs_done, console_keys = await repository.purge(session, keep_days)
    counts = {"idempotency_keys": keys, "finished_jobs": jobs_done, "console_keys": console_keys}
    log.info("Housekeeping purged %s", counts)
    return counts
