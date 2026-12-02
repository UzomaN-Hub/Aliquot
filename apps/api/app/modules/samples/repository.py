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
