from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalogue.models import Parameter, ReferenceRange, SpecimenType, Test

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter.


async def specimen_types(session: AsyncSession) -> list[SpecimenType]:
    return list(await session.scalars(select(SpecimenType).order_by(SpecimenType.name)))


async def add(session: AsyncSession, row: object) -> None:
    session.add(row)
    await session.flush()


async def test_codes(session: AsyncSession) -> set[str]:
    return set(await session.scalars(select(Test.code)))


async def list_tests(session: AsyncSession) -> list[tuple[Test, str, int]]:
    """Every test with its specimen name and how many parameters it reports."""
    counts = (
        select(Parameter.test_id, func.count().label("n")).group_by(Parameter.test_id).subquery()
    )
    rows = await session.execute(
        select(Test, SpecimenType.name, func.coalesce(counts.c.n, 0))
        .join(SpecimenType, SpecimenType.id == Test.specimen_type_id)
        .outerjoin(counts, counts.c.test_id == Test.id)
        .order_by(Test.section, Test.sort, Test.name)
    )
    return [(test, specimen, int(n)) for test, specimen, n in rows]


async def get_test(session: AsyncSession, test_id: UUID, *, lock: bool = False) -> Test | None:
    query = select(Test).where(Test.id == test_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def get_specimen(session: AsyncSession, specimen_id: UUID) -> SpecimenType | None:
    return await session.get(SpecimenType, specimen_id)


async def parameters(session: AsyncSession, test_id: UUID) -> list[Parameter]:
    rows = await session.scalars(
        select(Parameter).where(Parameter.test_id == test_id).order_by(Parameter.sort)
    )
    return list(rows)


async def get_parameter(
    session: AsyncSession, parameter_id: UUID, *, lock: bool = False
) -> Parameter | None:
    query = select(Parameter).where(Parameter.id == parameter_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def current_ranges(
    session: AsyncSession, parameter_ids: list[UUID]
) -> dict[UUID, list[ReferenceRange]]:
    """The ranges in use (not retired) for these parameters, in a stable order."""
    found: dict[UUID, list[ReferenceRange]] = {pid: [] for pid in parameter_ids}
    if not parameter_ids:
        return found
    rows = await session.scalars(
        select(ReferenceRange)
        .where(ReferenceRange.parameter_id.in_(parameter_ids), ReferenceRange.retired_at.is_(None))
        .order_by(ReferenceRange.sex, ReferenceRange.age_min_days)
    )
    for row in rows:
        found[row.parameter_id].append(row)
    return found


async def retire_ranges(
    session: AsyncSession, parameter_id: UUID, *, at: datetime, by: UUID
) -> None:
    await session.execute(
        update(ReferenceRange)
        .where(ReferenceRange.parameter_id == parameter_id, ReferenceRange.retired_at.is_(None))
        .values(retired_at=at, retired_by=by)
    )


async def update_test(session: AsyncSession, test_id: UUID, values: dict[str, object]) -> None:
    await session.execute(update(Test).where(Test.id == test_id).values(**values))


async def update_parameter(
    session: AsyncSession, parameter_id: UUID, values: dict[str, object]
) -> None:
    await session.execute(update(Parameter).where(Parameter.id == parameter_id).values(**values))


async def tests_by_id(session: AsyncSession, test_ids: list[UUID]) -> list[Test]:
    if not test_ids:
        return []
    return list(await session.scalars(select(Test).where(Test.id.in_(test_ids))))


async def specimen_by_code(session: AsyncSession, code: str) -> SpecimenType | None:
    return await session.scalar(select(SpecimenType).where(SpecimenType.code == code))


async def test_by_code(session: AsyncSession, code: str) -> Test | None:
    return await session.scalar(select(Test).where(Test.code == code))


async def last_sort(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.coalesce(func.max(Test.sort), 0))) or 0)
