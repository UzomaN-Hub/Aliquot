"""Microbiology list queries, always inside one lab's transaction (RLS adds the lab)."""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.micro.models import (
    Antibiotic,
    AntibioticPanel,
    AntibioticPanelItem,
    MicroReport,
    MicroVersion,
    Organism,
)


async def add(session: AsyncSession, row: object) -> None:
    session.add(row)
    await session.flush()


async def organisms(session: AsyncSession) -> list[Organism]:
    return list(await session.scalars(select(Organism).order_by(func.lower(Organism.name))))


async def antibiotics(session: AsyncSession) -> list[Antibiotic]:
    return list(
        await session.scalars(
            select(Antibiotic).order_by(func.lower(Antibiotic.class_), func.lower(Antibiotic.name))
        )
    )


async def panels(session: AsyncSession) -> list[AntibioticPanel]:
    return list(
        await session.scalars(select(AntibioticPanel).order_by(func.lower(AntibioticPanel.name)))
    )


async def panel_items(session: AsyncSession) -> dict[UUID, list[UUID]]:
    found: dict[UUID, list[UUID]] = {}
    rows = await session.execute(
        select(AntibioticPanelItem.panel_id, AntibioticPanelItem.antibiotic_id).order_by(
            AntibioticPanelItem.panel_id, AntibioticPanelItem.sort
        )
    )
    for panel_id, antibiotic_id in rows:
        found.setdefault(panel_id, []).append(antibiotic_id)
    return found


async def get_organism(session: AsyncSession, organism_id: UUID) -> Organism | None:
    return await session.get(Organism, organism_id, with_for_update=True)


async def get_antibiotic(session: AsyncSession, antibiotic_id: UUID) -> Antibiotic | None:
    return await session.get(Antibiotic, antibiotic_id, with_for_update=True)


async def get_panel(session: AsyncSession, panel_id: UUID) -> AntibioticPanel | None:
    return await session.get(AntibioticPanel, panel_id, with_for_update=True)


Listed = type[Organism] | type[Antibiotic] | type[AntibioticPanel]


async def name_taken(
    session: AsyncSession, model: Listed, name: str, except_id: UUID | None
) -> bool:
    """Names are unique per lab, ignoring case (the database's unique index too)."""
    query = select(func.count()).select_from(model).where(func.lower(model.name) == name.lower())
    if except_id is not None:
        query = query.where(model.id != except_id)
    return bool(await session.scalar(query))


async def antibiotic_ids(session: AsyncSession, ids: list[UUID]) -> set[UUID]:
    """Which of these antibiotics exist in this lab."""
    if not ids:
        return set()
    return set(await session.scalars(select(Antibiotic.id).where(Antibiotic.id.in_(ids))))


async def replace_panel_items(
    session: AsyncSession, lab_id: UUID, panel_id: UUID, antibiotic_ids: list[UUID]
) -> None:
    await session.execute(
        delete(AntibioticPanelItem).where(AntibioticPanelItem.panel_id == panel_id)
    )
    session.add_all(
        AntibioticPanelItem(lab_id=lab_id, panel_id=panel_id, antibiotic_id=a, sort=i)
        for i, a in enumerate(antibiotic_ids)
    )
    await session.flush()


# ── The work on a culture (decision 057) ─────────────────────────────────
async def reports_for_sample(
    session: AsyncSession, sample_id: UUID, *, lock: bool = False
) -> list[MicroReport]:
    query = select(MicroReport).where(MicroReport.sample_id == sample_id)
    if lock:
        query = query.with_for_update()
    return list(await session.scalars(query))


async def versions(session: AsyncSession, report_ids: list[UUID]) -> list[MicroVersion]:
    """Every version of these reports, newest first."""
    if not report_ids:
        return []
    return list(
        await session.scalars(
            select(MicroVersion)
            .where(MicroVersion.report_id.in_(report_ids))
            .order_by(MicroVersion.report_id, MicroVersion.version.desc())
        )
    )
