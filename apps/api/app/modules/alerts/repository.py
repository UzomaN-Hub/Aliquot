"""Alert queries. Every call except `due` runs inside one lab's transaction."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Section
from app.modules.alerts.models import AlertStatus, CriticalAlert


async def add(session: AsyncSession, alert: CriticalAlert) -> None:
    session.add(alert)
    await session.flush()


async def for_sample(session: AsyncSession, sample_id: UUID) -> list[CriticalAlert]:
    return list(
        await session.scalars(select(CriticalAlert).where(CriticalAlert.sample_id == sample_id))
    )


async def get(session: AsyncSession, alert_id: UUID, *, lock: bool = False) -> CriticalAlert | None:
    query = select(CriticalAlert).where(CriticalAlert.id == alert_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def open_alerts(session: AsyncSession, sections: list[Section] | None) -> list[CriticalAlert]:
    """Open alerts, oldest first (served by critical_alerts_open_idx)."""
    query = (
        select(CriticalAlert)
        .where(CriticalAlert.status == AlertStatus.OPEN)
        .order_by(CriticalAlert.raised_at)
    )
    if sections is not None:
        query = query.where(CriticalAlert.section.in_(sections))
    return list(await session.scalars(query))


async def closed_since(
    session: AsyncSession, sections: list[Section] | None, since: datetime
) -> list[CriticalAlert]:
    query = (
        select(CriticalAlert)
        .where(CriticalAlert.status != AlertStatus.OPEN, CriticalAlert.closed_at >= since)
        .order_by(CriticalAlert.closed_at.desc())
        .limit(100)
    )
    if sections is not None:
        query = query.where(CriticalAlert.section.in_(sections))
    return list(await session.scalars(query))


async def due(session: AsyncSession, limit: int) -> list[tuple[UUID, UUID]]:
    """Open alerts past their escalation time, in every lab: ids and labs only, through
    the one definer function the app role may call (migration 0021)."""
    rows = await session.execute(
        text("SELECT id, lab_id FROM critical_alerts_due(:limit)"), {"limit": limit}
    )
    return [(r.id, r.lab_id) for r in rows]


async def raised_between(
    session: AsyncSession, since: datetime, until: datetime, sections: list[Section]
) -> list[CriticalAlert]:
    """Alerts raised in [since, until) for the lab statement (critical_alerts_raised_idx)."""
    return list(
        await session.scalars(
            select(CriticalAlert)
            .where(
                CriticalAlert.raised_at >= since,
                CriticalAlert.raised_at < until,
                CriticalAlert.section.in_(sections),
            )
            .order_by(CriticalAlert.raised_at)
        )
    )
