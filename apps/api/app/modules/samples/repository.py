from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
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


# ── Front Desk's Home (PAGES 9, decision 053) ────────────────────────────
async def released_since(
    session: AsyncSession, since: datetime, limit: int
) -> list[tuple[Sample, datetime]]:
    """Released samples, newest release first, with when they were released
    (sample_events_released_idx). An amended sample released again appears once."""
    rows = await session.execute(
        select(Sample, SampleEvent.at)
        .join(SampleEvent, SampleEvent.sample_id == Sample.id)
        .where(
            SampleEvent.to_status == SampleStatus.RELEASED,
            SampleEvent.at >= since,
            Sample.status == SampleStatus.RELEASED,
        )
        .order_by(SampleEvent.at.desc())
        .limit(limit * 2)  # room for repeat releases, removed below
    )
    seen: set[UUID] = set()
    found: list[tuple[Sample, datetime]] = []
    for sample, at in rows:
        if sample.id not in seen:
            seen.add(sample.id)
            found.append((sample, at))
    return found[:limit]


async def awaiting_collection(session: AsyncSession, limit: int) -> list[Sample]:
    """Samples still to be taken from the patient, oldest first
    (samples_awaiting_collection_idx)."""
    return list(
        await session.scalars(
            select(Sample)
            .where(Sample.status == SampleStatus.AWAITING_COLLECTION)
            .order_by(Sample.created_at)
            .limit(limit)
        )
    )


# ── Home for the bench and the Manager (PAGES 9, decision 054) ────────────
async def bench_counts(
    session: AsyncSession, sections: list[Section], now: datetime
) -> dict[Section, tuple[int, int, int, int]]:
    """Per section: (waiting at the bench, overdue, STAT, waiting for verification).
    The two partial indexes (samples_worklist_idx, samples_verification_idx) hold
    exactly these samples."""
    waiting = Sample.status.in_(BENCH)
    rows = await session.execute(
        select(
            Sample.section,
            func.count().filter(waiting),
            func.count().filter(waiting, Sample.due_at < now),
            func.count().filter(waiting, Sample.is_stat),
            func.count().filter(Sample.status == SampleStatus.RESULTED),
        )
        .where(Sample.section.in_(sections), Sample.status.in_((*BENCH, SampleStatus.RESULTED)))
        .group_by(Sample.section)
    )
    found = {section: (0, 0, 0, 0) for section in sections}
    for section, *counts in rows:
        found[section] = (counts[0], counts[1], counts[2], counts[3])
    return found


async def reached_since(
    session: AsyncSession, statuses: tuple[SampleStatus, ...], since: datetime
) -> dict[SampleStatus, int]:
    """How many samples reached each status since `since` (sample_events_status_at_idx).
    A sample released, amended and released again counts once."""
    rows = await session.execute(
        select(SampleEvent.to_status, func.count(func.distinct(SampleEvent.sample_id)))
        .where(SampleEvent.to_status.in_(statuses), SampleEvent.at >= since)
        .group_by(SampleEvent.to_status)
    )
    found = dict.fromkeys(statuses, 0)
    for status, count in rows:
        found[status] = count
    return found


# ── The lab statement (decision 060) ─────────────────────────────────────
async def events_between(
    session: AsyncSession,
    statuses: tuple[SampleStatus, ...],
    since: datetime,
    until: datetime,
) -> list[tuple[UUID, SampleStatus, datetime]]:
    """(sample, status reached, when) for every event in [since, until), oldest first
    (sample_events_status_at_idx)."""
    rows = await session.execute(
        select(SampleEvent.sample_id, SampleEvent.to_status, SampleEvent.at)
        .where(
            SampleEvent.to_status.in_(statuses),
            SampleEvent.at >= since,
            SampleEvent.at < until,
        )
        .order_by(SampleEvent.at)
    )
    return [(sample_id, status, at) for sample_id, status, at in rows]


async def received_at(session: AsyncSession, sample_ids: list[UUID]) -> dict[UUID, datetime]:
    """When each sample was first received, whenever that was (its turnaround starts)."""
    if not sample_ids:
        return {}
    rows = await session.execute(
        select(SampleEvent.sample_id, func.min(SampleEvent.at))
        .where(
            SampleEvent.sample_id.in_(sample_ids),
            SampleEvent.to_status == SampleStatus.RECEIVED,
        )
        .group_by(SampleEvent.sample_id)
    )
    return {sample_id: at for sample_id, at in rows}
