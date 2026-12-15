"""Samples (FLOWS §3.4, decision 033): the containers a request needs.

Containers are made by requests inside its own transaction. Then each moves along
its life (decision 035): Front Desk marks it collected, the section's scientists
receive it or reject it; a rejection brings a recollection on the same request.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import realtime
from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.catalogue import service as catalogue
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.patients import service as patients
from app.modules.samples import repository
from app.modules.samples.models import Sample, SampleTest
from app.modules.samples.models import SampleStatus as SampleStatus
from app.modules.samples.reasons import RejectionReason
from app.modules.samples.schemas import (
    BenchPatient,
    BenchRequest,
    CollectRequest,
    RejectRequest,
    SampleOut,
    WorklistItem,
    WorklistOut,
)

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

# Two letters per section on the barcode: CP1 is the first chem path container.
SECTION_CODES: dict[Section, str] = {
    Section.CHEM_PATH: "CP",
    Section.HAEMATOLOGY: "HM",
    Section.MICROBIOLOGY: "MB",
}


@dataclass(frozen=True)
class SampleItem:
    """A requested test, with what it's collected in."""

    test_id: UUID
    code: str
    section: Section
    specimen_type_id: UUID
    specimen_name: str
    container: str


@dataclass(frozen=True)
class Container:
    id: UUID
    barcode: str
    section: Section
    specimen_name: str
    container: str
    status: SampleStatus
    tests: list[str]
    collected_at: datetime | None = None
    rejection_reason: str | None = None


def group(items: list[SampleItem]) -> list[list[SampleItem]]:
    """One container per (section, specimen type), in a stable order: by section, then
    by the first test's position on the request. Each bench gets its own tube even
    when two sections take the same specimen."""
    groups: dict[tuple[Section, UUID], list[SampleItem]] = {}
    for item in items:
        groups.setdefault((item.section, item.specimen_type_id), []).append(item)
    order = list(SECTION_CODES)
    return sorted(groups.values(), key=lambda g: order.index(g[0].section))


async def create_for_request(
    session: AsyncSession,
    *,
    lab_id: UUID,
    request_id: UUID,
    lab_no: str,
    items: list[SampleItem],
    by_user: UUID | None,
    is_stat: bool = False,
) -> list[Container]:
    """The request's containers, each with its barcode (e.g. 261202-0001-CP1), its tests
    and a first "created" event in its timeline."""
    rows: list[object] = []
    counters: dict[Section, int] = {}
    containers: list[Container] = []
    for tests in group(items):
        first = tests[0]
        counters[first.section] = counters.get(first.section, 0) + 1
        sample = Sample(
            id=uuid7(),
            lab_id=lab_id,
            request_id=request_id,
            barcode=f"{lab_no}-{SECTION_CODES[first.section]}{counters[first.section]}",
            section=first.section,
            specimen_type_id=first.specimen_type_id,
            specimen_name=first.specimen_name,
            container=first.container,
            status=SampleStatus.AWAITING_COLLECTION,
            is_stat=is_stat,
        )
        rows.append(sample)
        rows.extend(
            SampleTest(lab_id=lab_id, sample_id=sample.id, test_id=t.test_id, test_code=t.code)
            for t in tests
        )
        containers.append(
            Container(
                id=sample.id,
                barcode=sample.barcode,
                section=sample.section,
                specimen_name=sample.specimen_name,
                container=sample.container,
                status=sample.status,
                tests=sorted(t.code for t in tests),
            )
        )
    await repository.add_all(session, [r for r in rows if isinstance(r, Sample)])
    await repository.add_all(session, [r for r in rows if not isinstance(r, Sample)])
    await repository.add_all(
        session,
        [
            repository.event(lab_id, c.id, SampleStatus.AWAITING_COLLECTION, by_user)
            for c in containers
        ],
    )
    return containers


async def for_requests(
    session: AsyncSession, request_ids: list[UUID]
) -> dict[UUID, list[Container]]:
    samples = await repository.for_requests(session, request_ids)
    all_ids = [s.id for rows in samples.values() for s in rows]
    codes = await repository.test_codes(session, all_ids)
    return {
        rid: [
            Container(
                id=s.id,
                barcode=s.barcode,
                section=s.section,
                specimen_name=s.specimen_name,
                container=s.container,
                status=s.status,
                tests=codes[s.id],
                collected_at=s.collected_at,
                rejection_reason=s.rejection_reason,
            )
            for s in rows
        ]
        for rid, rows in samples.items()
    }


# ── A sample's life (FLOWS §3.5, §4.1, decision 035) ─────────────────────
# Each action is allowed only from certain statuses: one table, read by one function.
type SampleAction = Literal[
    "collect", "receive", "reject", "start", "result", "release", "send_back"
]

SAMPLE_ACTIONS: dict[SampleAction, tuple[frozenset[SampleStatus], SampleStatus]] = {
    "collect": (frozenset({SampleStatus.AWAITING_COLLECTION}), SampleStatus.COLLECTED),
    "receive": (frozenset({SampleStatus.COLLECTED}), SampleStatus.RECEIVED),
    # Unfit at the door, or found after spinning (haemolysed): always before results.
    "reject": (frozenset({SampleStatus.COLLECTED, SampleStatus.RECEIVED}), SampleStatus.REJECTED),
    # Result entry (decision 037): some values in, then all of them.
    "start": (frozenset({SampleStatus.RECEIVED}), SampleStatus.IN_PROGRESS),
    "result": (frozenset({SampleStatus.RECEIVED, SampleStatus.IN_PROGRESS}), SampleStatus.RESULTED),
    # Verification (decision 038).
    "release": (frozenset({SampleStatus.RESULTED}), SampleStatus.RELEASED),
    "send_back": (frozenset({SampleStatus.RESULTED}), SampleStatus.IN_PROGRESS),
}

_WHY_NOT: dict[SampleStatus, str] = {
    SampleStatus.AWAITING_COLLECTION: "Front Desk hasn't marked this sample collected yet.",
    SampleStatus.COLLECTED: "This sample was already marked collected.",
    SampleStatus.RECEIVED: "This sample was already received.",
    SampleStatus.REJECTED: "This sample was rejected. Its recollection has a new barcode.",
    SampleStatus.IN_PROGRESS: "Results are already being entered for this sample.",
    SampleStatus.RESULTED: "This sample already has results.",
    SampleStatus.RELEASED: "This sample's results are already released.",
}

SECTION_NAMES: dict[Section, str] = {
    Section.CHEM_PATH: "Chemical Pathology",
    Section.HAEMATOLOGY: "Haematology",
    Section.MICROBIOLOGY: "Medical Microbiology",
}

_BARCODE = re.compile(r"^[0-9]{6}-[0-9]{4}-[A-Z]{2}[0-9]{1,2}$")


def sample_not_found() -> AppError:
    return AppError(404, "sample_not_found", "No sample has that barcode in this lab.")


def _move(sample: Sample, action: SampleAction) -> SampleStatus:
    allowed_from, target = SAMPLE_ACTIONS[action]
    if sample.status not in allowed_from:
        raise AppError(409, "wrong_step", _WHY_NOT[sample.status])
    before = sample.status
    sample.status = target
    return before


def _check_section(claims: AccessClaims, sample: Sample) -> None:
    """Only the sample's own section receives or rejects it (ROLES.md)."""
    if sample.section.value not in claims.sections:
        raise AppError(
            403,
            "not_your_section",
            f"This sample belongs to {SECTION_NAMES[sample.section]}. Its scientists receive it.",
        )


async def _bench_request(session: AsyncSession, request_id: UUID) -> Any:
    # requests imports samples to make containers, so asking back is done lazily.
    from app.modules.requests import service as requests

    return await requests.for_bench(session, request_id)


async def _out(session: AsyncSession, sample: Sample) -> SampleOut:
    request = await _bench_request(session, sample.request_id)
    patient = await patients.patient_for_label(session, request.patient_id)
    recollection_of = (
        await repository.barcode_of(session, sample.recollection_of_id)
        if sample.recollection_of_id
        else None
    )
    return SampleOut(
        id=sample.id,
        barcode=sample.barcode,
        section=sample.section,
        specimen_name=sample.specimen_name,
        container=sample.container,
        status=sample.status,
        tests=[t.test_code for t in await repository.tests_of(session, sample.id)],
        collected_at=sample.collected_at,
        received_at=sample.received_at,
        rejected_at=sample.rejected_at,
        rejection_reason=sample.rejection_reason,
        due_at=sample.due_at,
        recollection_of=recollection_of,
        recollection=await repository.recollection_of(session, sample.id),
        request=BenchRequest(
            id=request.id,
            lab_no=request.lab_no,
            priority=request.priority,
            created_at=request.created_at,
            clinical_details=request.clinical_details,
        ),
        patient=BenchPatient(
            name=f"{patient.surname.upper()}, {patient.other_names}",
            sex=patient.sex.value,
            date_of_birth=patient.date_of_birth,
            dob_estimated=patient.dob_estimated,
        ),
    )


async def _record(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    sample: Sample,
    before: SampleStatus,
    action: str,
    after: dict[str, Any],
    note: str | None = None,
) -> None:
    """The sample's own timeline and the lab's audit log, in the same transaction."""
    event = repository.event(claims.lab_id, sample.id, sample.status, claims.user_id)
    event.from_status = before
    event.note = note
    await repository.add_all(session, [event])
    await audit.record(
        session,
        lab_id=claims.lab_id,
        actor_type=ActorType.USER,
        actor_id=claims.user_id,
        action=action,
        entity="sample",
        entity_id=sample.id,
        before={"status": before.value},
        after={"status": sample.status.value, "barcode": sample.barcode, **after},
        ip=client.ip,
    )


async def find(claims: AccessClaims, barcode: str) -> SampleOut:
    """Reception: what a scanned barcode is. Scanners may send lower case or spaces."""
    code = barcode.strip().upper()
    if not _BARCODE.match(code):
        raise sample_not_found()
    async with lab_transaction(claims.lab_id) as session:
        sample = await repository.by_barcode(session, code)
        if sample is None:
            raise sample_not_found()
        return await _out(session, sample)


async def collect(
    claims: AccessClaims,
    sample_id: UUID,
    body: CollectRequest,
    key: str | None,
    client: "ClientInfo",
) -> SampleOut | dict[str, Any]:
    """Front Desk took the sample from the patient (FLOWS §3.5): only once the request
    is paid or allowed pay later, like the labels."""

    async def action() -> SampleOut:
        sample = await repository.get(session, sample_id, lock=True)
        if sample is None:
            raise sample_not_found()
        request = await _bench_request(session, sample.request_id)
        if not request.payment_settled:
            raise AppError(
                409,
                "not_paid",
                "Collect once the request is paid, or once a manager allows pay later.",
            )
        now = datetime.now(UTC)
        collected_at = body.collected_at or now
        if collected_at > now + timedelta(minutes=2) or collected_at < now - timedelta(days=2):
            raise AppError(
                422,
                "collected_at_invalid",
                "The collection time must be in the last two days, not in the future.",
                "collected_at",
            )
        before = _move(sample, "collect")
        sample.collected_at = collected_at
        sample.collected_by = claims.user_id
        await session.flush()
        await _record(
            session,
            claims,
            client,
            sample,
            before,
            "sample.collected",
            {"collected_at": collected_at.isoformat()},
        )
        return await _out(session, sample)

    fingerprint = request_hash(["collect", str(sample_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def receive(
    claims: AccessClaims, sample_id: UUID, key: str | None, client: "ClientInfo"
) -> SampleOut | dict[str, Any]:
    """The section has the sample. Its turnaround clock runs from here: due = received +
    the longest TAT among its tests (decision 035)."""

    async def action() -> SampleOut:
        sample = await repository.get(session, sample_id, lock=True)
        if sample is None:
            raise sample_not_found()
        _check_section(claims, sample)
        before = _move(sample, "receive")
        now = datetime.now(UTC)
        tests = await repository.tests_of(session, sample.id)
        tats = await catalogue.tat_minutes(session, [t.test_id for t in tests])
        sample.received_at = now
        sample.received_by = claims.user_id
        sample.due_at = now + timedelta(minutes=max(tats.values(), default=0))
        await session.flush()
        await _record(
            session,
            claims,
            client,
            sample,
            before,
            "sample.received",
            {"due_at": sample.due_at.isoformat()},
        )
        return await _out(session, sample)

    fingerprint = request_hash(["receive", str(sample_id)])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    await _announce(claims, result, "sample.received")  # only once it's committed
    return result


async def reject(
    claims: AccessClaims,
    sample_id: UUID,
    body: RejectRequest,
    key: str | None,
    client: "ClientInfo",
) -> SampleOut | dict[str, Any]:
    """Unfit sample: rejected with a reason, and a recollection is made at once on the
    same request (FLOWS §4.1): a new container with a new barcode for Front Desk."""

    async def action() -> SampleOut:
        sample = await repository.get(session, sample_id, lock=True)
        if sample is None:
            raise sample_not_found()
        _check_section(claims, sample)
        note = (body.note or "").strip() or None
        if body.reason is RejectionReason.OTHER and note is None:
            raise AppError(422, "note_required", "Say what was wrong with the sample.", "note")
        before = _move(sample, "reject")
        sample.rejected_at = datetime.now(UTC)
        sample.rejected_by = claims.user_id
        sample.rejection_reason = body.reason.value
        await session.flush()
        again = await _recollect(session, claims, sample)
        await _record(
            session,
            claims,
            client,
            sample,
            before,
            "sample.rejected",
            {"reason": body.reason.value, "recollection": again.barcode},
            note=note,
        )
        return await _out(session, sample)

    fingerprint = request_hash(["reject", str(sample_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    await _announce(claims, result, "sample.rejected")
    return result


async def _recollect(session: AsyncSession, claims: AccessClaims, rejected: Sample) -> Sample:
    """Same container, same tests, the section's next number (CP1 rejected → CP3 when
    CP2 exists). It starts "awaiting collection"; Front Desk prints its label."""
    siblings = (await repository.for_requests(session, [rejected.request_id]))[rejected.request_id]
    lab_no, suffix = rejected.barcode.rsplit("-", 1)
    code = suffix[:2]
    used = [int(s.barcode.rsplit("-", 1)[1][2:]) for s in siblings if s.section is rejected.section]
    again = Sample(
        id=uuid7(),
        lab_id=rejected.lab_id,
        request_id=rejected.request_id,
        barcode=f"{lab_no}-{code}{max(used) + 1}",
        section=rejected.section,
        specimen_type_id=rejected.specimen_type_id,
        specimen_name=rejected.specimen_name,
        container=rejected.container,
        status=SampleStatus.AWAITING_COLLECTION,
        recollection_of_id=rejected.id,
        is_stat=rejected.is_stat,
    )
    await repository.add_all(session, [again])
    tests = await repository.tests_of(session, rejected.id)
    await repository.add_all(
        session,
        [
            SampleTest(
                lab_id=again.lab_id, sample_id=again.id, test_id=t.test_id, test_code=t.test_code
            )
            for t in tests
        ],
    )
    event = repository.event(
        claims.lab_id, again.id, SampleStatus.AWAITING_COLLECTION, claims.user_id
    )
    event.note = f"Recollection of {rejected.barcode}"
    await repository.add_all(session, [event])
    return again


async def _announce(claims: AccessClaims, result: SampleOut | dict[str, Any], change: str) -> None:
    """Tell the section's open worklists (decision 036). Ids only, no patient data."""
    sample = result if isinstance(result, SampleOut) else SampleOut.model_validate(result)
    await realtime.publish(
        claims.lab_id,
        sample.section.value,
        {"type": change, "section": sample.section.value, "sample_id": str(sample.id)},
    )


# ── Worklist (PAGES.md 20, FLOWS §4.2, decision 036) ─────────────────────
async def worklist(claims: AccessClaims, section: Section) -> WorklistOut:
    """A section's received samples: STAT first, then the earliest due."""
    return await _list(claims, section, repository.BENCH)


async def verification_queue(claims: AccessClaims, section: Section) -> WorklistOut:
    """A section's resulted samples waiting for a Chief Scientist (decision 038)."""
    return await _list(claims, section, repository.VERIFICATION)


async def _list(
    claims: AccessClaims, section: Section, statuses: tuple[SampleStatus, ...]
) -> WorklistOut:
    if section.value not in claims.sections:
        raise AppError(
            403,
            "not_your_section",
            f"You work in other sections. Ask a manager to add {SECTION_NAMES[section]}.",
        )
    async with lab_transaction(claims.lab_id) as session:
        rows = await repository.worklist(session, section, statuses)
        notes = await repository.sent_back(
            session, [s.id for s in rows if s.status is SampleStatus.IN_PROGRESS]
        )
        requests = await _bench_requests(session, [s.request_id for s in rows])
        people = await patients.patients_for_bench(
            session, [r.patient_id for r in requests.values()]
        )
        codes = await repository.test_codes(session, [s.id for s in rows])
    items: list[WorklistItem] = []
    for s in rows:
        request = requests[s.request_id]
        person = people[request.patient_id]
        items.append(
            WorklistItem(
                id=s.id,
                barcode=s.barcode,
                status=s.status,
                is_stat=s.is_stat,
                specimen_name=s.specimen_name,
                tests=codes[s.id],
                received_at=s.received_at,
                due_at=s.due_at,
                lab_no=request.lab_no,
                patient_name=f"{person.surname.upper()}, {person.other_names}",
                sex=person.sex.value,
                date_of_birth=person.date_of_birth,
                dob_estimated=person.dob_estimated,
                sent_back=notes.get(s.id),
            )
        )
    return WorklistOut(
        section=section, items=items, truncated=len(rows) >= repository.WORKLIST_LIMIT
    )


async def _bench_requests(session: AsyncSession, request_ids: list[UUID]) -> Any:
    from app.modules.requests import service as requests

    return await requests.for_bench_many(session, request_ids)


# ── For result entry (decision 037) ──────────────────────────────────────
@dataclass(frozen=True)
class EntrySample:
    id: UUID
    barcode: str
    section: Section
    status: SampleStatus
    is_stat: bool
    request_id: UUID
    collected_at: datetime | None
    received_at: datetime | None
    due_at: datetime | None
    test_ids: list[UUID]
    specimen_name: str


async def for_entry(
    session: AsyncSession, claims: AccessClaims, sample_id: UUID, *, lock: bool = False
) -> EntrySample:
    """A sample on the bench, for its own section's scientists only."""
    sample = await repository.get(session, sample_id, lock=lock)
    if sample is None:
        raise sample_not_found()
    _check_section(claims, sample)
    return await _entry(session, sample)


async def for_report(session: AsyncSession, sample_id: UUID) -> EntrySample:
    """A sample for its PDF report, made by the worker inside the lab's RLS (decision
    041). No person is asking, so there's no section to check."""
    sample = await repository.get(session, sample_id)
    if sample is None:
        raise sample_not_found()
    return await _entry(session, sample)


async def _entry(session: AsyncSession, sample: Sample) -> EntrySample:
    return EntrySample(
        id=sample.id,
        barcode=sample.barcode,
        section=sample.section,
        status=sample.status,
        is_stat=sample.is_stat,
        request_id=sample.request_id,
        collected_at=sample.collected_at,
        received_at=sample.received_at,
        due_at=sample.due_at,
        test_ids=[t.test_id for t in await repository.tests_of(session, sample.id)],
        specimen_name=sample.specimen_name,
    )


async def mark_results(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    sample_id: UUID,
    *,
    complete: bool,
) -> SampleStatus:
    """Move the sample when values arrive: in progress while some are missing,
    resulted (off to verification) once all are in. Inside the caller's transaction."""
    sample = await repository.get(session, sample_id, lock=True)
    if sample is None:
        raise sample_not_found()
    target: SampleAction = "result" if complete else "start"
    if sample.status is SAMPLE_ACTIONS[target][1]:
        return sample.status  # already there
    if sample.status is SampleStatus.RESULTED and not complete:
        return sample.status  # values are never removed, so it can't become partial
    before = _move(sample, target)
    await session.flush()
    await _record(
        session,
        claims,
        client,
        sample,
        before,
        "sample.resulted" if complete else "sample.in_progress",
        {},
    )
    return sample.status


async def announce(claims: AccessClaims, section: Section, sample_id: UUID, change: str) -> None:
    """For callers outside this module: tell the section's open worklists."""
    await realtime.publish(
        claims.lab_id,
        section.value,
        {"type": change, "section": section.value, "sample_id": str(sample_id)},
    )


# ── Verification (decision 038) ──────────────────────────────────────────
async def verify_step(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    sample_id: UUID,
    action: Literal["release", "send_back"],
    note: str | None = None,
) -> SampleStatus:
    """Released, or sent back to the bench with the Chief Scientist's note. Inside the
    caller's transaction."""
    sample = await repository.get(session, sample_id, lock=True)
    if sample is None:
        raise sample_not_found()
    _check_section(claims, sample)
    before = _move(sample, action)
    await session.flush()
    await _record(
        session,
        claims,
        client,
        sample,
        before,
        "sample.released" if action == "release" else "sample.sent_back",
        {"note": note} if note else {},
        note=note,
    )
    return sample.status


async def return_note(session: AsyncSession, sample_id: UUID) -> str | None:
    return (await repository.sent_back(session, [sample_id])).get(sample_id)


async def released_samples_for(
    session: AsyncSession, request_ids: list[UUID], section: Section
) -> list[UUID]:
    """A patient's released samples in a section: where previous results live."""
    return await repository.released_for_requests(session, request_ids, section)


async def audit_labels(
    session: AsyncSession, sample_ids: list[UUID]
) -> dict[UUID, tuple[str, Section]]:
    """Barcode and section per sample, for the audit log screen (PAGES 34)."""
    rows = await repository.many(session, list(set(sample_ids)))
    return {s.id: (s.barcode, s.section) for s in rows}


async def id_for_barcode(session: AsyncSession, barcode: str) -> UUID | None:
    found = await repository.by_barcode(session, barcode.strip().upper())
    return found.id if found else None


@dataclass(frozen=True)
class AlertSample:
    barcode: str
    section: Section
    request_id: UUID


async def alert_samples(session: AsyncSession, sample_ids: list[UUID]) -> dict[UUID, AlertSample]:
    """What the alerts page shows about each sample (decision 045)."""
    rows = await repository.many(session, list(set(sample_ids)))
    return {s.id: AlertSample(s.barcode, s.section, s.request_id) for s in rows}


# ── Front Desk's Home (PAGES 9, decision 053) ────────────────────────────
@dataclass(frozen=True)
class HomeSample:
    id: UUID
    barcode: str
    request_id: UUID
    section: Section
    tests: list[str]
    at: datetime  # released at, or made at (waiting to be collected)


async def released_since(session: AsyncSession, since: datetime, limit: int) -> list[HomeSample]:
    """Results ready to give out: released since `since`, newest first."""
    rows = await repository.released_since(session, since, limit)
    codes = await repository.test_codes(session, [s.id for s, _ in rows])
    return [HomeSample(s.id, s.barcode, s.request_id, s.section, codes[s.id], at) for s, at in rows]


async def awaiting_collection(session: AsyncSession, limit: int) -> list[HomeSample]:
    """Samples still to be taken from the patient, oldest first."""
    rows = await repository.awaiting_collection(session, limit)
    codes = await repository.test_codes(session, [s.id for s in rows])
    return [
        HomeSample(s.id, s.barcode, s.request_id, s.section, codes[s.id], s.created_at)
        for s in rows
    ]


# ── Home for the bench and the Manager (PAGES 9, decision 054) ────────────
@dataclass(frozen=True)
class BenchCounts:
    waiting: int  # received or in progress
    overdue: int  # waiting and past its due time
    stat: int  # waiting and STAT
    to_verify: int  # results entered, waiting for a Chief Scientist


async def bench_counts(
    session: AsyncSession, sections: list[Section]
) -> dict[Section, BenchCounts]:
    counts = await repository.bench_counts(session, sections, datetime.now(UTC))
    return {section: BenchCounts(*row) for section, row in counts.items()}


async def reached_since(session: AsyncSession, since: datetime) -> dict[str, int]:
    """Samples received, released and rejected since `since` (the lab's midnight)."""
    statuses = (SampleStatus.RECEIVED, SampleStatus.RELEASED, SampleStatus.REJECTED)
    counts = await repository.reached_since(session, statuses, since)
    return {status.value: count for status, count in counts.items()}


# ── The lab statement (decision 060) ─────────────────────────────────────
@dataclass(frozen=True)
class StatementSample:
    """A sample that was received, rejected or released in a statement's period."""

    id: UUID
    barcode: str
    section: Section
    request_id: UUID
    specimen_name: str
    status: SampleStatus
    rejection_reason: str | None
    tests: list[str]
    received_at: datetime | None  # first received, whenever that was
    received_in_period: bool
    rejected_in_period: bool
    released_at: datetime | None  # released in the period


async def for_statement(
    session: AsyncSession, since: datetime, until: datetime, sections: list[Section]
) -> list[StatementSample]:
    """Every sample of these sections received, rejected or released in [since, until),
    oldest event first. Inside the worker's lab transaction."""
    statuses = (SampleStatus.RECEIVED, SampleStatus.REJECTED, SampleStatus.RELEASED)
    events = await repository.events_between(session, statuses, since, until)
    seen: dict[UUID, dict[SampleStatus, datetime]] = {}
    for sample_id, status, at in events:
        seen.setdefault(sample_id, {})[status] = at  # the latest of each kind wins
    rows = {s.id: s for s in await repository.many(session, list(seen))}
    wanted = [sid for sid in seen if sid in rows and rows[sid].section in sections]
    codes = await repository.test_codes(session, wanted)
    first_received = await repository.received_at(session, wanted)
    return [
        StatementSample(
            id=sid,
            barcode=rows[sid].barcode,
            section=rows[sid].section,
            request_id=rows[sid].request_id,
            specimen_name=rows[sid].specimen_name,
            status=rows[sid].status,
            rejection_reason=rows[sid].rejection_reason,
            tests=codes[sid],
            received_at=first_received.get(sid),
            received_in_period=SampleStatus.RECEIVED in seen[sid],
            rejected_in_period=SampleStatus.REJECTED in seen[sid],
            released_at=seen[sid].get(SampleStatus.RELEASED),
        )
        for sid in wanted
    ]
