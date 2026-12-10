"""Report queries, always inside one lab's transaction."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.delivery.models import LinkAudience, ReportPdf, ResultLink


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


async def newest(session: AsyncSession, sample_id: UUID) -> ReportPdf | None:
    return await session.scalar(
        select(ReportPdf)
        .where(ReportPdf.sample_id == sample_id)
        .order_by(ReportPdf.version.desc())
        .limit(1)
    )


# ── Result links ─────────────────────────────────────────────────────────
async def lab_for_token(session: AsyncSession, token_hash: str) -> UUID | None:
    """Which lab a link belongs to: the one cross-lab read the public page has."""
    found: UUID | None = await session.scalar(
        text("SELECT result_link_lab(:hash)"), {"hash": token_hash}
    )
    return found


async def link_by_hash(session: AsyncSession, token_hash: str) -> ResultLink | None:
    return await session.scalar(
        select(ResultLink).where(ResultLink.token_hash == token_hash).with_for_update()
    )


async def link(session: AsyncSession, link_id: UUID) -> ResultLink | None:
    return await session.get(ResultLink, link_id)


async def revoke_live(
    session: AsyncSession, sample_id: UUID, audience: LinkAudience, now: datetime
) -> int:
    result = await session.execute(
        update(ResultLink)
        .where(
            ResultLink.sample_id == sample_id,
            ResultLink.audience == audience,
            ResultLink.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return int(getattr(result, "rowcount", 0) or 0)


async def add_link(session: AsyncSession, row: ResultLink) -> None:
    session.add(row)
    await session.flush()


async def live_patient_links(
    session: AsyncSession, sample_ids: list[UUID], now: datetime
) -> dict[UUID, datetime]:
    """When each sample's working patient link was made, if it has one
    (result_links_live_idx). Front Desk's Home, decision 053."""
    if not sample_ids:
        return {}
    rows = await session.execute(
        select(ResultLink.sample_id, func.max(ResultLink.created_at))
        .where(
            ResultLink.sample_id.in_(sample_ids),
            ResultLink.audience == LinkAudience.PATIENT,
            ResultLink.revoked_at.is_(None),
            ResultLink.expires_at > now,
        )
        .group_by(ResultLink.sample_id)
    )
    return {sample_id: made for sample_id, made in rows}
