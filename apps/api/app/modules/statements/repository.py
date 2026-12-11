"""Statement queries, always inside one lab's transaction (RLS adds the lab)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.statements.models import Statement

RECENT = 50


async def add(session: AsyncSession, row: Statement) -> None:
    session.add(row)
    await session.flush()


async def get(session: AsyncSession, statement_id: UUID, *, lock: bool = False) -> Statement | None:
    return await session.get(Statement, statement_id, with_for_update=lock)


async def recent(session: AsyncSession) -> list[Statement]:
    """The newest statements first (statements_recent_idx)."""
    return list(
        await session.scalars(
            select(Statement).order_by(Statement.requested_at.desc()).limit(RECENT)
        )
    )
