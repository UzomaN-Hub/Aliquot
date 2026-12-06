"""Report queries, always inside one lab's transaction."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.delivery.models import ReportPdf


async def for_sample(session: AsyncSession, sample_id: UUID) -> list[ReportPdf]:
    return list(
        await session.scalars(
            select(ReportPdf).where(ReportPdf.sample_id == sample_id).order_by(ReportPdf.version)
        )
    )


async def get(session: AsyncSession, report_id: UUID) -> ReportPdf | None:
    return await session.get(ReportPdf, report_id)


async def made_for_event(session: AsyncSession, event_id: UUID) -> bool:
    found = await session.scalar(select(ReportPdf.id).where(ReportPdf.source_event_id == event_id))
    return found is not None


async def latest_version(session: AsyncSession, sample_id: UUID) -> int:
    found = await session.scalar(
        select(func.max(ReportPdf.version)).where(ReportPdf.sample_id == sample_id)
    )
    return found or 0


async def add(session: AsyncSession, report: ReportPdf) -> None:
    session.add(report)
    await session.flush()
