"""The Celery app: how the API hands work to the worker, and how the worker is set up
(ARCHITECTURE.md §10, decision 040).

Two queues, so a slow job never holds up an urgent one:
- `critical`: the outbox relay and, from Stage 10, critical-value alerts.
- `default`: PDFs, ordinary messages, reports.

Redis is the broker (the post box between API and worker). No result backend: the
outbox table is where we see what happened, not Celery.
"""

from functools import lru_cache
from typing import Final

from celery import Celery
from celery.schedules import crontab
from kombu import Queue

from app.core.config import get_settings

CRITICAL: Final = "critical"
DEFAULT: Final = "default"

RELAY_TASK: Final = "outbox.relay"
PROCESS_TASK: Final = "outbox.process"
ALERTS_TASK: Final = "alerts.sweep"
HOUSEKEEPING_TASK: Final = "housekeeping.purge"

# How often Beat sweeps for due events: the safety net when a nudge is lost, and the
# clock that brings failed events back for another try.
SWEEP_SECONDS: Final = 30.0


@lru_cache
def get_celery() -> Celery:
    settings = get_settings()
    app = Celery("aliquot", broker=settings.redis_url, set_as_current=False)
    app.conf.update(
        task_default_queue=DEFAULT,
        # A worker started without -Q listens to both. With several worker processes a
        # long PDF occupies one, and the others keep taking critical work.
        # Each queue gets its own routing key; without one both would share
        # `default`, and every job would land in both queues and run twice.
        task_queues=(
            Queue(CRITICAL, routing_key=CRITICAL),
            Queue(DEFAULT, routing_key=DEFAULT),
        ),
        task_ignore_result=True,
        # A task is removed from the queue only once it finished, so a worker that
        # dies mid-job doesn't lose it. Jobs are idempotent, so running twice is safe.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        # Publishing from a request must never hang it: fail fast, Beat catches up.
        broker_connection_timeout=2,
        broker_transport_options={"socket_timeout": 2, "socket_connect_timeout": 2},
        broker_connection_retry_on_startup=True,
        timezone="UTC",
        enable_utc=True,
        beat_schedule={
            "outbox-sweep": {
                "task": RELAY_TASK,
                "schedule": SWEEP_SECONDS,
                "options": {"queue": CRITICAL, "expires": SWEEP_SECONDS},
            },
            # Critical alerts climb a level when nobody acknowledges in time (decision 045).
            "alerts-sweep": {
                "task": ALERTS_TASK,
                "schedule": 60.0,
                "options": {"queue": CRITICAL, "expires": 60.0},
            },
            # Old idempotency keys and finished jobs, once a day at 03:00 UTC (063).
            "housekeeping": {
                "task": HOUSEKEEPING_TASK,
                "schedule": crontab(hour=3, minute=0),
                "options": {"queue": DEFAULT, "expires": 3600.0},
            },
        },
    )
    return app
