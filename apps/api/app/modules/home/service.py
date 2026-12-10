"""Home, by role (PAGES 9, decision 053).

Home only reads: it gathers short lists from other modules' services, inside one
lab-scoped transaction, and changes nothing. Front Desk's Home answers the three
questions of the front desk: whose results can I give out, whose samples are still to
be taken, and who still has to pay.
"""

from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.security import AccessClaims
from app.modules.delivery import service as delivery
from app.modules.home.schemas import CollectItem, FrontDeskHome, PayItem, ReadyItem
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.samples import service as samples

READY_DAYS: Final = 3  # released in the last 3 days: patients come back within a day or two
LIST_SIZE: Final = 30


async def front_desk(claims: AccessClaims) -> FrontDeskHome:
    """Front Desk and the Manager (who covers the desk when needed, ROLES.md)."""
    if not {"front_desk", "manager"} & set(claims.roles):
        raise AppError(403, "forbidden", "This page is for Front Desk and the Manager.")
    since = datetime.now(UTC) - timedelta(days=READY_DAYS)
    async with lab_transaction(claims.lab_id) as session:
        ready = await samples.released_since(session, since, LIST_SIZE)
        to_collect = await samples.awaiting_collection(session, LIST_SIZE)
        to_pay = await requests.awaiting_payment(session, LIST_SIZE)

        info = await requests.for_bench_many(
            session, [s.request_id for s in ready] + [s.request_id for s in to_collect]
        )
        people = await patients.patients_for_bench(
            session, [r.patient_id for r in info.values()] + [r.patient_id for r in to_pay]
        )
        links = await delivery.live_patient_links(session, [s.id for s in ready])

    def name(patient_id: UUID) -> str:
        person = people[patient_id]
        return f"{person.surname.upper()}, {person.other_names}"

    return FrontDeskHome(
        ready=[
            ReadyItem(
                sample_id=s.id,
                barcode=s.barcode,
                request_id=s.request_id,
                lab_no=info[s.request_id].lab_no,
                patient_name=name(info[s.request_id].patient_id),
                has_phone=bool(people[info[s.request_id].patient_id].phone),
                section=s.section,
                tests=s.tests,
                released_at=s.at,
                link_made_at=links.get(s.id),
            )
            for s in ready
        ],
        to_collect=[
            CollectItem(
                sample_id=s.id,
                barcode=s.barcode,
                request_id=s.request_id,
                lab_no=info[s.request_id].lab_no,
                patient_name=name(info[s.request_id].patient_id),
                section=s.section,
                tests=s.tests,
                since=s.at,
            )
            for s in to_collect
        ],
        to_pay=[
            PayItem(
                request_id=r.id,
                lab_no=r.lab_no,
                patient_name=name(r.patient_id),
                amount_kobo=r.amount_kobo,
                since=r.created_at,
            )
            for r in to_pay
        ],
        ready_days=READY_DAYS,
    )
