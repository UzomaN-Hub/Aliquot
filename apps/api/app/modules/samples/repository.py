from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Section
from app.modules.samples.models import Sample, SampleEvent, SampleStatus, SampleTest

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter.


async def add_all(session: AsyncSession, rows: list[object]) -> None:
    session.add_all(rows)
    await session.flush()


async def for_requests(session: AsyncSession, request_ids: list[UUID]) -> dict[UUID, list[Sample]]:
    found: dict[UUID, list[Sample]] = {rid: [] for rid in request_ids}
    if not request_ids:
        return found
    rows = await session.scalars(
        select(Sample).where(Sample.request_id.in_(request_ids)).order_by(Sample.barcode)
    )
    for row in rows:
        found[row.request_id].append(row)
    return found


async def test_codes(session: AsyncSession, sample_ids: list[UUID]) -> dict[UUID, list[str]]:
    found: dict[UUID, list[str]] = {sid: [] for sid in sample_ids}
    if not sample_ids:
        return found
    rows = await session.execute(
        select(SampleTest.sample_id, SampleTest.test_code)
        .where(SampleTest.sample_id.in_(sample_ids))
        .order_by(SampleTest.test_code)
    )
    for sample_id, code in rows:
        found[sample_id].append(code)
    return found


def event(lab_id: UUID, sample_id: UUID, to_status: object, by_user: UUID | None) -> SampleEvent:
    return SampleEvent(lab_id=lab_id, sample_id=sample_id, to_status=to_status, by_user=by_user)


async def get(session: AsyncSession, sample_id: UUID, *, lock: bool = False) -> Sample | None:
    query = select(Sample).where(Sample.id == sample_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def by_barcode(session: AsyncSession, barcode: str) -> Sample | None:
    """Uses the unique (lab_id, barcode) index; RLS adds the lab."""
    return await session.scalar(select(Sample).where(Sample.barcode == barcode))


async def tests_of(session: AsyncSession, sample_id: UUID) -> list[SampleTest]:
    rows = await session.scalars(
        select(SampleTest).where(SampleTest.sample_id == sample_id).order_by(SampleTest.test_code)
    )
    return list(rows)


async def barcode_of(session: AsyncSession, sample_id: UUID) -> str | None:
    return await session.scalar(select(Sample.barcode).where(Sample.id == sample_id))


async def recollection_of(session: AsyncSession, sample_id: UUID) -> str | None:
    """The barcode of the sample made to replace this one, if it was rejected."""
    return await session.scalar(
        select(Sample.barcode).where(Sample.recollection_of_id == sample_id)
    )


WORKLIST_LIMIT = 300


BENCH = (SampleStatus.RECEIVED, SampleStatus.IN_PROGRESS)
VERIFICATION = (SampleStatus.RESULTED,)


async def worklist(
    session: AsyncSession, section: Section, statuses: tuple[SampleStatus, ...] = BENCH
) -> list[Sample]:
    """A section's samples in these statuses, STAT first, then the earliest due. Matches
    samples_worklist_idx (bench, migration 0014) and samples_verification_idx (resulted,
    migration 0016) column for column, so no sort is needed."""
    rows = await session.scalars(
        select(Sample)
        .where(Sample.section == section, Sample.status.in_(statuses))
        .order_by(Sample.is_stat.desc(), Sample.due_at)
        .limit(WORKLIST_LIMIT)
    )
    return list(rows)


async def sent_back(session: AsyncSession, sample_ids: list[UUID]) -> dict[UUID, str]:
    """The latest "sent back" note for each sample that has one (resulted → in progress)."""
    if not sample_ids:
        return {}
    rows = await session.execute(
        select(SampleEvent.sample_id, SampleEvent.note)
        .where(
            SampleEvent.sample_id.in_(sample_ids),
            SampleEvent.from_status == SampleStatus.RESULTED,
            SampleEvent.to_status == SampleStatus.IN_PROGRESS,
        )
        .order_by(SampleEvent.at)
    )
    return {sample_id: note or "" for sample_id, note in rows}


async def released_for_requests(
    session: AsyncSession, request_ids: list[UUID], section: Section
) -> list[UUID]:
    if not request_ids:
        return []
    rows = await session.scalars(
        select(Sample.id).where(
            Sample.request_id.in_(request_ids),
            Sample.section == section,
            Sample.status == SampleStatus.RELEASED,
        )
    )
    return list(rows)


async def many(session: AsyncSession, sample_ids: list[UUID]) -> list[Sample]:
    if not sample_ids:
        return []
    return list(await session.scalars(select(Sample).where(Sample.id.in_(sample_ids))))
