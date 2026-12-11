"""Home, by role (PAGES 9, decision 053).

Home only reads: it gathers short lists from other modules' services, inside one
lab-scoped transaction, and changes nothing.
- Front Desk: whose results can I give out, whose samples are still to be taken, and
  who still has to pay (decision 053).
- Scientists and Chief Scientists: how much is waiting in my sections, how much is
  late or STAT, and (Chief Scientists) how much is waiting for me to verify (054).
- The Manager: today so far, from the lab's midnight (054).
"""

from datetime import UTC, datetime, time, timedelta
from typing import Final
from uuid import UUID

from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.security import AccessClaims
from app.modules.delivery import service as delivery
from app.modules.home.schemas import (
    BenchHome,
    BenchSection,
    CollectItem,
    FrontDeskHome,
    PayItem,
    ReadyItem,
    Today,
)
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.samples import service as samples
from app.modules.tenants import service as tenants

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


async def bench(claims: AccessClaims) -> BenchHome:
    """The caller's own sections. Lab Scientists never verify, so they get no
    "to verify" figure (ROLES.md)."""
    if not {"lab_scientist", "chief_scientist"} & set(claims.roles):
        raise AppError(403, "forbidden", "This page is for the scientists of a section.")
    chief = "chief_scientist" in claims.roles
    sections = [Section(s) for s in sorted(claims.sections)]
    async with lab_transaction(claims.lab_id) as session:
        counts = await samples.bench_counts(session, sections)
    return BenchHome(
        sections=[
            BenchSection(
                section=section,
                waiting=counts[section].waiting,
                overdue=counts[section].overdue,
                stat=counts[section].stat,
                to_verify=counts[section].to_verify if chief else None,
            )
            for section in sections
        ]
    )


async def today(claims: AccessClaims) -> Today:
    """The Manager's figures for today, from midnight in the lab's own timezone."""
    if "manager" not in claims.roles:
        raise AppError(403, "forbidden", "Today's figures are for the Manager.")
    async with lab_transaction(claims.lab_id) as session:
        zone = await tenants.lab_timezone(session, claims.lab_id)
        midnight = datetime.combine(datetime.now(zone).date(), time.min, tzinfo=zone)
        since = midnight.astimezone(UTC)
        made, taken = await requests.today_counts(session, since)
        reached = await samples.reached_since(session, since)
    return Today(
        since=since,
        requests=made,
        received=reached["received"],
        released=reached["released"],
        rejected=reached["rejected"],
        paid_kobo=taken,
    )
