"""Idempotency for lab writes (decision 027), against real Postgres.

No lab write route exists yet (Staff arrives next), so these call the helper the
way every future write will: inside a lab transaction, around the real write.
"""

import asyncio
import sys
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any
from uuid import UUID

import pytest
from pydantic import BaseModel
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit.service import ActorType, record
from app.modules.idempotency.service import request_hash, run_once
from app.testing import make_lab, make_user

KEY = "key-0001-abcdef"


class Saved(BaseModel):
    id: UUID
    note: str


def _run[T](coro: Coroutine[Any, Any, T]) -> T:
    # psycopg's async mode needs the selector event loop on Windows (decision 011).
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    return asyncio.run(coro, loop_factory=factory)


def _claims(lab: UUID, user: UUID) -> AccessClaims:
    return AccessClaims(user_id=user, lab_id=lab, session_id=uuid7(), roles=(), sections=())


def _write(
    session: AsyncSession, claims: AccessClaims, note: str
) -> Callable[[], Awaitable[Saved]]:
    """A stand-in for a real write: one audit row per run, so we can count runs."""

    async def action() -> Saved:
        await record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="test.write",
            entity="test",
            entity_id=None,
            after={"note": note},
        )
        return Saved(id=uuid7(), note=note)

    return action


async def _call(claims: AccessClaims, key: str | None, note: str) -> Saved | dict[str, Any]:
    async with lab_transaction(claims.lab_id) as session:
        return await run_once(
            session, claims, key, request_hash({"note": note}), _write(session, claims, note)
        )


def _runs(db: Connection) -> int:
    return int(db.execute(text("SELECT count(*) FROM audit_log")).scalar() or 0)


@pytest.fixture
def claims(db: Connection) -> AccessClaims:
    lab = make_lab(db, "demo")
    return _claims(lab, make_user(db, lab))


def test_a_retry_returns_the_same_answer_and_writes_once(
    db: Connection, claims: AccessClaims
) -> None:
    first = _run(_call(claims, KEY, "hello"))
    again = _run(_call(claims, KEY, "hello"))

    assert isinstance(first, Saved)
    assert again == first.model_dump(mode="json")  # the stored answer, same id
    assert _runs(db) == 1


def test_the_same_key_with_a_different_body_is_refused(
    db: Connection, claims: AccessClaims
) -> None:
    _run(_call(claims, KEY, "hello"))
    with pytest.raises(AppError) as error:
        _run(_call(claims, KEY, "something else"))
    assert error.value.code == "idempotency_key_reused"
    assert _runs(db) == 1


def test_without_a_key_every_call_runs(db: Connection, claims: AccessClaims) -> None:
    _run(_call(claims, None, "hello"))
    _run(_call(claims, None, "hello"))
    assert _runs(db) == 2


def test_keys_belong_to_one_person(db: Connection, claims: AccessClaims) -> None:
    colleague = _claims(claims.lab_id, make_user(db, claims.lab_id, "grace@demo-lab.example"))
    _run(_call(claims, KEY, "hello"))
    _run(_call(colleague, KEY, "hello"))  # same key, another person: their own write
    assert _runs(db) == 2


def test_two_copies_arriving_together_write_once(db: Connection, claims: AccessClaims) -> None:
    async def both() -> list[Saved | dict[str, Any]]:
        return list(await asyncio.gather(_call(claims, KEY, "hello"), _call(claims, KEY, "hello")))

    first, second = _run(both())

    ids = {str(r.id) if isinstance(r, Saved) else r["id"] for r in (first, second)}
    assert len(ids) == 1  # one write; the other copy waited and got its answer
    assert _runs(db) == 1


def test_stored_answers_stay_inside_their_lab(
    app_db: Connection, db: Connection, claims: AccessClaims
) -> None:
    other = make_lab(db, "other")
    _run(_call(claims, KEY, "hello"))
    with app_db.begin():
        app_db.execute(
            text("SELECT set_config('app.current_lab_id', :id, true)"), {"id": str(other)}
        )
        assert app_db.execute(text("SELECT count(*) FROM idempotency_keys")).scalar() == 0
