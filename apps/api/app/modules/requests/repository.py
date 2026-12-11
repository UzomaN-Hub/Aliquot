from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.requests.models import LabRequest, PaymentStatus, RequestItem

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter.


async def next_lab_no(session: AsyncSession, lab_id: UUID, day: date) -> int:
    """Today's next number, in one atomic statement: the first request of the day
    inserts 1, every later one adds 1 under the row's lock. Two desks can't collide."""
    value = await session.scalar(
        text(
            "INSERT INTO lab_no_counters (lab_id, day, last) VALUES (:lab, :day, 1) "
            "ON CONFLICT (lab_id, day) DO UPDATE SET last = lab_no_counters.last + 1 "
            "RETURNING last"
        ),
        {"lab": lab_id, "day": day},
    )
    return int(value)


async def add(session: AsyncSession, request: LabRequest, items: list[RequestItem]) -> None:
    session.add(request)
    await session.flush()
    session.add_all(items)
    await session.flush()


async def get(session: AsyncSession, request_id: UUID, *, lock: bool = False) -> LabRequest | None:
    query = select(LabRequest).where(LabRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def items(session: AsyncSession, request_ids: list[UUID]) -> dict[UUID, list[RequestItem]]:
    found: dict[UUID, list[RequestItem]] = {rid: [] for rid in request_ids}
    if not request_ids:
        return found
    rows = await session.scalars(
        select(RequestItem)
        .where(RequestItem.request_id.in_(request_ids))
        .order_by(RequestItem.section, RequestItem.test_name)
    )
    for row in rows:
        found[row.request_id].append(row)
    return found


async def for_patient(session: AsyncSession, patient_id: UUID) -> list[LabRequest]:
    rows = await session.scalars(
        select(LabRequest)
        .where(LabRequest.patient_id == patient_id)
        .order_by(LabRequest.created_at.desc())
        .limit(50)
    )
    return list(rows)


async def many(session: AsyncSession, request_ids: list[UUID]) -> list[LabRequest]:
    if not request_ids:
        return []
    return list(await session.scalars(select(LabRequest).where(LabRequest.id.in_(request_ids))))


async def awaiting_payment(session: AsyncSession, limit: int) -> list[LabRequest]:
    """Requests not yet paid (and not allowed to pay later), oldest first
    (requests_awaiting_payment_idx). Front Desk's Home, decision 053."""
    return list(
        await session.scalars(
            select(LabRequest)
            .where(LabRequest.payment_status == PaymentStatus.AWAITING)
            .order_by(LabRequest.created_at)
            .limit(limit)
        )
    )


async def today_counts(session: AsyncSession, since: datetime) -> tuple[int, int]:
    """(requests made, kobo taken) since `since`: requests_created_idx and
    requests_paid_at_idx. The Manager's Home, decision 054."""
    made = await session.scalar(
        select(func.count()).select_from(LabRequest).where(LabRequest.created_at >= since)
    )
    taken = await session.scalar(
        select(func.coalesce(func.sum(LabRequest.amount_kobo), 0)).where(
            LabRequest.paid_at >= since
        )
    )
    return int(made or 0), int(taken or 0)
