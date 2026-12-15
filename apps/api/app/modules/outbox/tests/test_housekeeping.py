"""Housekeeping (decision 063): old idempotency keys and finished jobs go; recent ones,
failed jobs and every clinical record stay."""

import asyncio
import sys
from collections.abc import Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from app.core.ids import uuid7
from app.modules.outbox import service as outbox
from app.testing import make_lab, make_user


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    loop = asyncio.SelectorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coroutine)
    finally:
        loop.close()


def _key(db: Connection, lab: UUID, user: UUID, key: str, days_old: int) -> None:
    db.execute(
        text(
            "INSERT INTO idempotency_keys (lab_id, user_id, key, request_hash, response_status, "
            "response_body, created_at) VALUES (:lab, :user, :key, 'h', 200, '{}', :at)"
        ),
        {"lab": lab, "user": user, "key": key, "at": datetime.now(UTC) - timedelta(days=days_old)},
    )


def _job(db: Connection, lab: UUID, *, processed_days: int | None, failed: bool = False) -> None:
    when = (
        datetime.now(UTC) - timedelta(days=processed_days) if processed_days is not None else None
    )
    db.execute(
        text(
            "INSERT INTO outbox (id, lab_id, event_type, processed_at, failed_at) "
            "VALUES (:id, :lab, 'results.released', :done, :failed)"
        ),
        {
            "id": uuid7(),
            "lab": lab,
            "done": None if failed else when,
            "failed": when if failed else None,
        },
    )


def test_old_keys_and_finished_jobs_go_the_rest_stays(db: Connection) -> None:
    lab = make_lab(db, "housekeeping")
    user = make_user(db, lab, "keeper@housekeeping.example")
    _key(db, lab, user, "old-key-1234", days_old=45)
    _key(db, lab, user, "new-key-1234", days_old=2)
    _job(db, lab, processed_days=45)  # finished long ago: goes
    _job(db, lab, processed_days=2)  # finished recently: stays
    _job(db, lab, processed_days=45, failed=True)  # failed: stays for the console
    _job(db, lab, processed_days=None)  # still waiting: stays
    db.commit()

    purged = _run(outbox.housekeeping(keep_days=30))

    assert purged == {"idempotency_keys": 1, "finished_jobs": 1, "console_keys": 0}
    keys = db.execute(text("SELECT key FROM idempotency_keys WHERE lab_id = :l"), {"l": lab})
    assert keys.scalars().all() == ["new-key-1234"]
    left = db.execute(text("SELECT count(*) FROM outbox WHERE lab_id = :l"), {"l": lab})
    assert left.scalar() == 3


def test_the_app_role_still_cannot_delete_directly(app_db: Connection) -> None:
    """Only the function deletes: the app role itself has no DELETE on these tables."""
    privileges = app_db.execute(
        text(
            "SELECT has_table_privilege('aliquot_app', 'idempotency_keys', 'DELETE'), "
            "has_table_privilege('aliquot_app', 'outbox', 'DELETE')"
        )
    ).one()
    assert tuple(privileges) == (False, False)
