"""The Celery side of the outbox (decision 040): queues route apart, the relay hands
each due event to its queue, and the process task handles it once."""

from typing import Any

import pytest
from sqlalchemy import Connection, text

from app.core import jobs
from app.core.db import lab_transaction
from app.modules.outbox import service as outbox
from app.testing import make_lab
from app.workers import tasks


def test_each_queue_has_its_own_routing_key() -> None:
    # Sharing a key would put every job in both queues, and it would run twice.
    queues = {q.name: q.routing_key for q in jobs.get_celery().conf.task_queues}
    assert queues == {jobs.CRITICAL: jobs.CRITICAL, jobs.DEFAULT: jobs.DEFAULT}


def test_beat_sweeps_the_outbox_on_the_critical_queue() -> None:
    sweep = jobs.get_celery().conf.beat_schedule["outbox-sweep"]
    assert (sweep["task"], sweep["options"]["queue"]) == (jobs.RELAY_TASK, jobs.CRITICAL)


def test_relay_then_process(db: Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = make_lab(db, "demo")

    async def emit() -> None:
        async with lab_transaction(lab) as session:
            await outbox.emit(session, lab, "results.released", {"sample_id": "s-1"})

    tasks.run(emit())
    sent: list[tuple[str, list[str], str]] = []

    def send_task(name: str, *, args: list[str], queue: str, **_: Any) -> None:
        sent.append((name, args, queue))

    monkeypatch.setattr(jobs.get_celery(), "send_task", send_task)
    handled: list[str] = []

    async def handle(_session: object, event: outbox.Event) -> None:
        handled.append(event.event_type)

    monkeypatch.setattr(tasks, "handle", handle)  # the real handlers have their own tests

    assert tasks.relay() == 1
    event_id = db.execute(text("SELECT id FROM outbox")).scalar_one()
    assert sent == [(jobs.PROCESS_TASK, [str(event_id), str(lab)], jobs.DEFAULT)]

    assert tasks.process(str(event_id), str(lab)) == "done"
    assert tasks.process(str(event_id), str(lab)) == "skipped"
    assert handled == ["results.released"]
    assert db.execute(text("SELECT processed_at FROM outbox")).scalar() is not None


def test_beat_sweeps_critical_alerts_every_minute_on_the_critical_queue() -> None:
    sweep = jobs.get_celery().conf.beat_schedule["alerts-sweep"]
    assert (sweep["task"], sweep["schedule"], sweep["options"]["queue"]) == (
        jobs.ALERTS_TASK,
        60.0,
        jobs.CRITICAL,
    )
    assert jobs.ALERTS_TASK in jobs.get_celery().tasks
