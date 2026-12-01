"""Idempotency for lab writes (CLAUDE.md "every write accepts Idempotency-Key",
decision 027).

A write runs once per key. Retrying with the same key and the same body returns the
stored answer; the same key with a different body is refused. The answer is saved in
the SAME transaction as the write itself, so a write can never happen without its
answer being kept (or the other way round). That's why this is a helper each write
calls, not a middleware: a middleware runs outside the route's transaction.

Use it inside a lab transaction:

    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(
            session, claims, key, request_hash(body), lambda: do_the_write(session, body)
        )
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import AccessClaims
from app.modules.idempotency import repository


def request_hash(payload: object) -> str:
    """A fingerprint of the request body: same body, same hash (key order ignored)."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def key_reused() -> AppError:
    return AppError(
        422,
        "idempotency_key_reused",
        "This request key was already used for a different request.",
    )


async def run_once[T: BaseModel](
    session: AsyncSession,
    claims: AccessClaims,
    key: str | None,
    fingerprint: str,
    action: Callable[[], Awaitable[T]],
    *,
    stored_copy: Callable[[T], dict[str, Any]] | None = None,
) -> T | dict[str, Any]:
    """Run `action` once per key for this person in this lab.

    `stored_copy` decides what is kept for replays; by default the whole answer.
    Leave one-time secrets (a new invite link, recovery codes) out of it: a replay
    must not hand them out again.
    """
    if key is None:
        return await action()
    await repository.wait_for_key(session, claims.lab_id, claims.user_id, key)
    stored = await repository.get(session, claims.lab_id, claims.user_id, key)
    if stored is not None:
        if stored.request_hash != fingerprint:
            raise key_reused()
        return stored.response_body
    response = await action()
    body = stored_copy(response) if stored_copy else response.model_dump(mode="json")
    await repository.save(
        session,
        lab_id=claims.lab_id,
        user_id=claims.user_id,
        key=key,
        request_hash=fingerprint,
        status=200,
        body=body,
    )
    return response
