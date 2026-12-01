from typing import Any
from uuid import UUID

from sqlalchemy import func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.idempotency.models import IdempotencyKey

# Runs inside a lab-scoped transaction: RLS adds the lab filter.


async def wait_for_key(session: AsyncSession, lab_id: UUID, user_id: UUID, key: str) -> None:
    """Hold a lock on this (lab, person, key) until the transaction ends, so two copies
    of one request arriving together run one after the other: the second then finds
    the first one's stored answer instead of doing the work again."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"idempotency:{lab_id}:{user_id}:{key}"},
    )


async def get(
    session: AsyncSession, lab_id: UUID, user_id: UUID, key: str
) -> IdempotencyKey | None:
    return await session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.lab_id == lab_id,
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.key == key,
        )
    )


async def save(
    session: AsyncSession,
    *,
    lab_id: UUID,
    user_id: UUID,
    key: str,
    request_hash: str,
    status: int,
    body: dict[str, Any],
) -> None:
    await session.execute(
        insert(IdempotencyKey).values(
            lab_id=lab_id,
            user_id=user_id,
            key=key,
            request_hash=request_hash,
            response_status=status,
            response_body=body,
            created_at=func.now(),
        )
    )
