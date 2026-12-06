"""The outbox (decision 040): events commit with their change, are handled once inside
their lab, are retried with backoff, and end as done or failed. The app can move an
event along but never rewrite or delete it.
"""

import asyncio
import sys
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.outbox import service as outbox
from app.modules.outbox.service import Event, EventError
from app.testing import make_lab
from app.workers.handlers import HANDLERS


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    return asyncio.run(coroutine, **options)


def _emit(lab: UUID, sample: str = "s-1") -> UUID:
    async def go() -> None:
        async with lab_transaction(lab) as session:
            await outbox.emit(session, lab, "results.released", {"sample_id": sample})

    _run(go())
    return lab


def _row(db: Connection) -> Any:
    return db.execute(
        text("SELECT id, attempts, available_at, processed_at, failed_at, last_error FROM outbox")
    ).one()


class Recorder:
    def __init__(self, error: Exception | None = None) -> None:
        self.seen: list[Event] = []
        self.error = error

    async def __call__(self, session: AsyncSession, event: Event) -> None:
        self.seen.append(event)
        if self.error is not None:
            raise self.error


@pytest.fixture
def lab(db: Connection) -> UUID:
    return make_lab(db, "demo")


def test_an_event_is_handled_once_inside_its_lab(db: Connection, lab: UUID) -> None:
    _emit(lab)
    due = _run(outbox.claim_due())
    assert [(d.lab_id, d.event_type) for d in due] == [(lab, "results.released")]

    handler = Recorder()
    assert _run(outbox.process(due[0].id, lab, handler)) == "done"
    assert _run(outbox.process(due[0].id, lab, handler)) == "skipped"  # a duplicate task

    assert [(e.event_type, e.payload) for e in handler.seen] == [
        ("results.released", {"sample_id": "s-1"})
    ]
    row = _row(db)
    assert (row.attempts, row.failed_at, row.last_error) == (1, None, None)
    assert row.processed_at is not None


def test_a_claimed_event_is_leased_and_not_handed_out_twice(db: Connection, lab: UUID) -> None:
    other = make_lab(db, "other")
    _emit(lab)
    _emit(other)

    first = _run(outbox.claim_due())
    assert {d.lab_id for d in first} == {lab, other}  # the sweep sees every lab
    assert _run(outbox.claim_due()) == []  # leased for 5 minutes

    db.execute(text("UPDATE outbox SET available_at = now() - interval '1 second'"))
    assert len(_run(outbox.claim_due())) == 2  # a lost worker's lease runs out


def test_an_event_is_invisible_from_another_lab(db: Connection, lab: UUID) -> None:
    other = make_lab(db, "other")
    _emit(lab)
    event_id = _row(db).id

    handler = Recorder()
    assert _run(outbox.process(event_id, other, handler)) == "skipped"
    assert handler.seen == []
    assert _row(db).processed_at is None


def test_failures_are_retried_with_backoff_then_marked_failed(db: Connection, lab: UUID) -> None:
    _emit(lab)
    event_id = _row(db).id
    # The message could hold patient data, so only the class name is kept.
    failing = Recorder(RuntimeError("Eze Obi K 6.5"))

    started = datetime.now(UTC)
    assert _run(outbox.process(event_id, lab, failing)) == "retry"
    row = _row(db)
    assert (row.attempts, row.last_error, row.processed_at) == (1, "RuntimeError", None)
    assert timedelta(seconds=25) < row.available_at - started < timedelta(seconds=40)

    assert _run(outbox.process(event_id, lab, failing)) == "retry"
    assert timedelta(seconds=110) < _row(db).available_at - started < timedelta(seconds=130)
    assert _run(outbox.process(event_id, lab, failing)) == "retry"  # 8 minutes

    # Our own errors say what went wrong, in words chosen to be safe to keep.
    safe = Recorder(EventError("Storage not reachable"))
    assert _run(outbox.process(event_id, lab, safe)) == "failed"
    row = _row(db)
    assert (row.attempts, row.last_error) == (4, "EventError: Storage not reachable")
    assert row.failed_at is not None
    assert _run(outbox.claim_due()) == []  # a failed event waits for a person, not a sweep
    assert _run(outbox.process(event_id, lab, Recorder())) == "skipped"


def test_a_failed_handler_leaves_none_of_its_changes(db: Connection, lab: UUID) -> None:
    _emit(lab)

    async def half_done(session: AsyncSession, event: Event) -> None:
        await audit.record(
            session,
            lab_id=event.lab_id,
            actor_type=ActorType.SYSTEM,
            actor_id=None,
            action="report.generated",
            entity="sample",
            entity_id=None,
        )
        raise RuntimeError("after writing")

    assert _run(outbox.process(_row(db).id, lab, half_done)) == "retry"
    assert db.execute(text("SELECT count(*) FROM audit_log")).scalar() == 0


def test_a_change_that_rolls_back_leaves_no_event(db: Connection, lab: UUID) -> None:
    async def go() -> None:
        async with lab_transaction(lab) as session:
            await outbox.emit(session, lab, "results.released", {"sample_id": "s-1"})
            raise ValueError("the change failed")

    with pytest.raises(ValueError, match="the change failed"):
        _run(go())
    assert db.execute(text("SELECT count(*) FROM outbox")).scalar() == 0


def test_unknown_events_are_refused(lab: UUID) -> None:
    async def go() -> None:
        async with lab_transaction(lab) as session:
            await outbox.emit(session, lab, "results.misspelt", {})

    with pytest.raises(ValueError, match="Unknown outbox event"):
        _run(go())


def test_the_app_can_move_an_event_along_but_never_rewrite_or_delete_it(
    db: Connection, app_db: Connection, lab: UUID
) -> None:
    _emit(lab)
    for statement in (
        "UPDATE outbox SET payload = '{}'::jsonb",
        "UPDATE outbox SET event_type = 'results.amended'",
        "DELETE FROM outbox",
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            app_db.execute(text(statement))
        app_db.rollback()


def test_every_event_type_has_a_handler_entry() -> None:
    assert set(HANDLERS) == set(outbox.QUEUES)


def test_a_lost_nudge_never_breaks_the_request(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> None:
        raise ConnectionError("redis down")

    monkeypatch.setattr(outbox, "_send_relay", broken)
    _run(outbox.nudge())  # no exception: Beat's sweep picks the event up
