from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.results.models import Result, TestRun, TestRunStatus

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter.


async def runs_for_sample(
    session: AsyncSession, sample_id: UUID, *, lock: bool = False
) -> list[TestRun]:
    query = select(TestRun).where(TestRun.sample_id == sample_id)
    if lock:
        query = query.with_for_update()
    return list(await session.scalars(query))


async def current_results(session: AsyncSession, run_ids: list[UUID]) -> list[Result]:
    """Uses results_current_idx (test_run_id, parameter_id) WHERE is_current."""
    if not run_ids:
        return []
    rows = await session.scalars(
        select(Result).where(Result.test_run_id.in_(run_ids), Result.is_current.is_(True))
    )
    return list(rows)


async def add(session: AsyncSession, rows: list[object]) -> None:
    session.add_all(rows)
    await session.flush()


async def retire(session: AsyncSession, result_ids: list[UUID]) -> None:
    """Mark old versions not current. The only change the database allows on results."""
    if not result_ids:
        return
    await session.execute(update(Result).where(Result.id.in_(result_ids)).values(is_current=False))


async def previous(
    session: AsyncSession, sample_ids: list[UUID], parameter_ids: list[UUID]
) -> dict[UUID, tuple[Result, TestRun]]:
    """Each parameter's latest RELEASED value among these samples (the patient's earlier
    samples): what the Chief Scientist compares against (FLOWS §5.2)."""
    if not sample_ids or not parameter_ids:
        return {}
    rows = await session.execute(
        select(Result, TestRun)
        .join(TestRun, TestRun.id == Result.test_run_id)
        .where(
            TestRun.sample_id.in_(sample_ids),
            TestRun.status.in_([TestRunStatus.RELEASED, TestRunStatus.AMENDED]),
            Result.parameter_id.in_(parameter_ids),
            Result.is_current.is_(True),
        )
        .order_by(Result.parameter_id, TestRun.released_at.desc())
        .ext(distinct_on(Result.parameter_id))  # the latest one per parameter
    )
    return {result.parameter_id: (result, run) for result, run in rows}


async def replaced_values(session: AsyncSession, current: list[Result]) -> dict[UUID, Result]:
    """For each current value past version 1, the row it replaced ("was 6.5")."""
    later = [r for r in current if r.version > 1]
    if not later:
        return {}
    rows = await session.scalars(
        select(Result)
        .where(
            Result.test_run_id.in_({r.test_run_id for r in later}),
            Result.parameter_id.in_({r.parameter_id for r in later}),
            Result.is_current.is_(False),
        )
        .order_by(Result.parameter_id, Result.version.desc())
        .ext(distinct_on(Result.parameter_id))
    )
    return {row.parameter_id: row for row in rows}


async def by_ids(session: AsyncSession, result_ids: list[UUID]) -> list[Result]:
    if not result_ids:
        return []
    return list(await session.scalars(select(Result).where(Result.id.in_(result_ids))))
