"""Celery tasks: thin wrappers that run the outbox service on the worker's event loop.

The database code is async; Celery tasks are plain functions. Each worker process
keeps ONE event loop for its lifetime, so pooled database connections (which belong
to a loop) are reused from task to task instead of being reopened every time.
"""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any
from uuid import UUID

from celery import Celery

from app.core import jobs
from app.modules.alerts import service as alerts
from app.modules.outbox import service as outbox
from app.workers.handlers import handle

_loop: asyncio.AbstractEventLoop | None = None


def run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    global _loop  # one loop per worker process, created on first use
    if _loop is None or _loop.is_closed():
        # psycopg's async driver needs the selector loop on Windows.
        _loop = asyncio.SelectorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
    return _loop.run_until_complete(coroutine)


def relay() -> int:
    """Hand every due event to the queue its work belongs on."""
    due = run(outbox.claim_due())
    for event in due:
        jobs.get_celery().send_task(
            jobs.PROCESS_TASK,
            args=[str(event.id), str(event.lab_id)],
            queue=outbox.queue_for(event.event_type),
        )
    return len(due)


def process(event_id: str, lab_id: str) -> str:
    return run(outbox.process(UUID(event_id), UUID(lab_id), handle))


def sweep_alerts() -> int:
    """Move overdue critical alerts up a level (decision 045)."""
    return run(alerts.escalate_due())


def housekeeping() -> dict[str, int]:
    """Delete old idempotency keys and finished jobs (decision 063)."""
    return run(outbox.housekeeping())


def register(app: Celery) -> None:
    app.task(name=jobs.RELAY_TASK)(relay)
    app.task(name=jobs.PROCESS_TASK)(process)
    app.task(name=jobs.ALERTS_TASK)(sweep_alerts)
    app.task(name=jobs.HOUSEKEEPING_TASK)(housekeeping)
