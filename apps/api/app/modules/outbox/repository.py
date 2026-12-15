"""Outbox queries. Every call except `claim_due` runs inside one lab's transaction."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.modules.outbox.models import OutboxEvent


@dataclass(frozen=True)
class Due:
    id: UUID
    lab_id: UUID
    event_type: str


async def add(
    session: AsyncSession, lab_id: UUID, event_type: str, payload: dict[str, Any]
) -> None:
    # No RETURNING: nothing needs reading back, and the write stays one round trip.
    await session.execute(
        insert(OutboxEvent).values(
            id=uuid7(), lab_id=lab_id, event_type=event_type, payload=payload
        )
    )


async def claim_due(session: AsyncSession, limit: int, lease_seconds: int) -> list[Due]:
    """Due events from every lab, each leased so no other sweep hands it out meanwhile.
    The only cross-lab read the app role has (migration 0017)."""
    rows = await session.execute(
        text("SELECT id, lab_id, event_type FROM outbox_claim_due(:limit, :lease)"),
        {"limit": limit, "lease": lease_seconds},
    )
    return [Due(id=r.id, lab_id=r.lab_id, event_type=r.event_type) for r in rows]


async def lock_waiting(session: AsyncSession, event_id: UUID) -> OutboxEvent | None:
    """The event, locked for this transaction, if it still waits. Another worker
    holding it, or an event already done or failed, gives None."""
    return await session.scalar(
        select(OutboxEvent)
        .where(
            OutboxEvent.id == event_id,
            OutboxEvent.processed_at.is_(None),
            OutboxEvent.failed_at.is_(None),
        )
        .with_for_update(skip_locked=True)
    )


async def sample_jobs(session: AsyncSession, sample_id: str) -> tuple[bool, bool]:
    # Waiting events sit in the small `outbox_due_idx`; failed ones are few and rare.
    row = (
        await session.execute(
            text("""
            SELECT
              EXISTS (SELECT 1 FROM outbox WHERE processed_at IS NULL AND failed_at IS NULL
                        AND payload->>'sample_id' = :sample) AS waiting,
              EXISTS (SELECT 1 FROM outbox WHERE failed_at IS NOT NULL
                        AND payload->>'sample_id' = :sample) AS failed
            """),
            {"sample": sample_id},
        )
    ).one()
    return bool(row.waiting), bool(row.failed)


async def purge(session: AsyncSession, keep_days: int) -> tuple[int, int, int]:
    """Through housekeeping_purge (migration 0031): (idempotency keys, finished jobs,
    console idempotency keys) deleted. Across all labs; the function decides what."""
    row = (
        await session.execute(text("SELECT * FROM housekeeping_purge(:days)"), {"days": keep_days})
    ).one()
    return int(row.purged_keys), int(row.purged_jobs), int(row.purged_console_keys)
