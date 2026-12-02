from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.samples.models import Sample, SampleEvent, SampleTest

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
