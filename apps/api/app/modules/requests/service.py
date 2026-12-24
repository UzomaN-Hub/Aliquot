"""Requests (PAGES 15-16, FLOWS §3, decision 031).

Front Desk makes a request and records payment; a Manager may allow "pay later";
everyone signed in can read one (scientists need the clinical details). Prices are
copied onto the request when it's made. Every change is audited and idempotent.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.barcodes import code128_svg
from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.catalogue import service as catalogue
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.patients import service as patients
from app.modules.requests import repository
from app.modules.requests.models import LabRequest, PaymentStatus, Priority, RequestItem
from app.modules.requests.schemas import (
    ContainerOut,
    CreateRequest,
    DoctorRef,
    LabelOut,
    LabelsOut,
    PaymentRequest,
    RequestItemOut,
    RequestOut,
)
from app.modules.samples import service as samples
from app.modules.samples.service import SampleItem, SampleStatus
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo


def request_not_found() -> AppError:
    return AppError(404, "request_not_found", "We couldn't find that request.")


async def _out(session: AsyncSession, request: LabRequest) -> RequestOut:
    doctor = await patients.doctor(session, request.doctor_id) if request.doctor_id else None
    items = (await repository.items(session, [request.id]))[request.id]
    containers = await _containers(session, request)
    return RequestOut(
        id=request.id,
        lab_no=request.lab_no,
        patient_id=request.patient_id,
        doctor=DoctorRef(id=doctor.id, name=doctor.name, facility=doctor.facility)
        if doctor
        else None,
        priority=request.priority,
        clinical_details=request.clinical_details,
        amount_kobo=request.amount_kobo,
        payment_status=request.payment_status,
        payment_method=request.payment_method,
        paid_at=request.paid_at,
        pay_later_reason=request.pay_later_reason,
        created_at=request.created_at,
        items=[
            RequestItemOut(
                test_id=i.test_id,
                code=i.test_code,
                name=i.test_name,
                section=i.section,
                price_kobo=i.price_kobo,
            )
            for i in items
        ],
        containers=[
            ContainerOut(
                id=c.id,
                barcode=c.barcode,
                section=c.section,
                specimen_name=c.specimen_name,
                container=c.container,
                status=c.status.value,
                tests=c.tests,
                collected_at=c.collected_at,
                rejection_reason=c.rejection_reason,
            )
            for c in containers
        ],
    )


async def _containers(session: AsyncSession, request: LabRequest) -> list[samples.Container]:
    """The request's containers. A request made before samples existed gets them now,
    from its tests' specimens (so its labels can print)."""
    found = (await samples.for_requests(session, [request.id]))[request.id]
    if found:
        return found
    items = (await repository.items(session, [request.id]))[request.id]
    specimens = await catalogue.test_specimens(session, [i.test_id for i in items])
    return await samples.create_for_request(
        session,
        lab_id=request.lab_id,
        request_id=request.id,
        lab_no=request.lab_no,
        is_stat=request.priority is Priority.STAT,
        items=[
            SampleItem(
                test_id=s.test_id,
                code=s.code,
                section=s.section,
                specimen_type_id=s.specimen_type_id,
                specimen_name=s.specimen_name,
                container=s.container,
            )
            for s in specimens
        ],
        by_user=None,
    )


async def _audit(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    action: str,
    request_id: UUID,
    after: dict[str, Any],
) -> None:
    await audit.record(
        session,
        lab_id=claims.lab_id,
        actor_type=ActorType.USER,
        actor_id=claims.user_id,
        action=action,
        entity="request",
        entity_id=request_id,
        after=after,
        ip=client.ip,
    )


# ── Reading ──────────────────────────────────────────────────────────────
async def get(claims: AccessClaims, request_id: UUID) -> RequestOut:
    async with lab_transaction(claims.lab_id) as session:
        request = await repository.get(session, request_id)
        if request is None:
            raise request_not_found()
        return await _out(session, request)


async def for_patient(claims: AccessClaims, patient_id: UUID) -> list[RequestOut]:
    async with lab_transaction(claims.lab_id) as session:
        # A patient outside this lab is "not found", as on every other endpoint, rather
        # than an empty list (the isolation sweep, decision 072).
        if not await patients.patient_exists(session, patient_id):
            raise patients.patient_not_found()
        return [await _out(session, r) for r in await repository.for_patient(session, patient_id)]


# ── Making a request (Front Desk) ────────────────────────────────────────
async def create(
    claims: AccessClaims, body: CreateRequest, key: str | None, client: "ClientInfo"
) -> RequestOut | dict[str, Any]:
    if len(set(body.test_ids)) != len(body.test_ids):
        raise AppError(422, "test_twice", "Each test can only be on a request once.", "tests")
    details = body.clinical_details.strip() if body.clinical_details else None

    async def action() -> RequestOut:
        if not await patients.patient_exists(session, body.patient_id):
            raise patients.patient_not_found()
        if body.doctor_id and await patients.doctor(session, body.doctor_id) is None:
            raise AppError(404, "doctor_not_found", "We couldn't find that doctor.", "doctor")
        tests = await catalogue.requestable_tests(session, body.test_ids)
        today = datetime.now(await tenants.lab_timezone(session, claims.lab_id)).date()
        number = await repository.next_lab_no(session, claims.lab_id, today)
        request = LabRequest(
            id=uuid7(),
            lab_id=claims.lab_id,
            lab_no=f"{today:%y%m%d}-{number:04d}",
            patient_id=body.patient_id,
            doctor_id=body.doctor_id,
            priority=body.priority,
            clinical_details=details or None,
            amount_kobo=sum(t.price_kobo for t in tests),
            created_by=claims.user_id,
        )
        await repository.add(
            session,
            request,
            [
                RequestItem(
                    lab_id=claims.lab_id,
                    request_id=request.id,
                    test_id=t.id,
                    section=t.section,
                    price_kobo=t.price_kobo,
                    test_code=t.code,
                    test_name=t.name,
                )
                for t in tests
            ],
        )
        await samples.create_for_request(
            session,
            lab_id=claims.lab_id,
            request_id=request.id,
            lab_no=request.lab_no,
            is_stat=request.priority is Priority.STAT,
            items=[
                SampleItem(
                    test_id=t.id,
                    code=t.code,
                    section=t.section,
                    specimen_type_id=t.specimen_type_id,
                    specimen_name=t.specimen_name,
                    container=t.container,
                )
                for t in tests
            ],
            by_user=claims.user_id,
        )
        await _audit(
            session,
            claims,
            client,
            "request.created",
            request.id,
            {
                "lab_no": request.lab_no,
                "tests": [t.code for t in tests],
                "amount_kobo": request.amount_kobo,
                "priority": request.priority.value,
            },
        )
        await session.refresh(request)
        return await _out(session, request)

    fingerprint = request_hash(["request", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


# ── Payment ──────────────────────────────────────────────────────────────
async def record_payment(
    claims: AccessClaims,
    request_id: UUID,
    body: PaymentRequest,
    key: str | None,
    client: "ClientInfo",
) -> RequestOut | dict[str, Any]:
    """Front Desk takes the full amount. Also settles a "pay later" request."""

    async def action() -> RequestOut:
        request = await repository.get(session, request_id, lock=True)
        if request is None:
            raise request_not_found()
        if request.payment_status is PaymentStatus.PAID:
            raise AppError(409, "already_paid", "This request is already paid.")
        if body.amount_kobo != request.amount_kobo:
            raise AppError(
                422,
                "amount_mismatch",
                "The amount doesn't match the request's total. Reload and check the total.",
                "amount",
            )
        before = request.payment_status.value
        request.payment_status = PaymentStatus.PAID
        request.payment_method = body.method
        request.paid_at = datetime.now(UTC)
        request.paid_by = claims.user_id
        request.pay_later_reason = None
        await _audit(
            session,
            claims,
            client,
            "request.paid",
            request.id,
            {"from": before, "method": body.method.value, "amount_kobo": request.amount_kobo},
        )
        await session.flush()
        return await _out(session, request)

    fingerprint = request_hash(["pay", str(request_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def allow_pay_later(
    claims: AccessClaims, request_id: UUID, reason: str, key: str | None, client: "ClientInfo"
) -> RequestOut | dict[str, Any]:
    """A Manager lets a corporate or HMO patient pay later (FLOWS §3)."""

    async def action() -> RequestOut:
        request = await repository.get(session, request_id, lock=True)
        if request is None:
            raise request_not_found()
        if request.payment_status is not PaymentStatus.AWAITING:
            raise AppError(409, "not_awaiting", "Only an unpaid request can be put on pay later.")
        request.payment_status = PaymentStatus.PAY_LATER
        request.pay_later_reason = reason.strip()
        await _audit(
            session, claims, client, "request.pay_later", request.id, {"reason": reason.strip()}
        )
        await session.flush()
        return await _out(session, request)

    fingerprint = request_hash(["pay_later", str(request_id), reason])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


# ── For samples (decision 035) ───────────────────────────────────────────
@dataclass(frozen=True)
class BenchRequestInfo:
    id: UUID
    lab_no: str
    priority: str
    created_at: datetime
    clinical_details: str | None
    patient_id: UUID
    payment_settled: bool
    doctor_id: UUID | None


async def for_bench(session: AsyncSession, request_id: UUID) -> BenchRequestInfo:
    """What reception shows about a sample's request, inside the caller's transaction."""
    request = await repository.get(session, request_id)
    if request is None:
        raise request_not_found()
    return _bench_info(request)


async def for_bench_many(
    session: AsyncSession, request_ids: list[UUID]
) -> dict[UUID, BenchRequestInfo]:
    return {r.id: _bench_info(r) for r in await repository.many(session, list(set(request_ids)))}


def _bench_info(request: LabRequest) -> BenchRequestInfo:
    return BenchRequestInfo(
        id=request.id,
        lab_no=request.lab_no,
        priority=request.priority.value,
        created_at=request.created_at,
        clinical_details=request.clinical_details,
        patient_id=request.patient_id,
        payment_settled=request.payment_status is not PaymentStatus.AWAITING,
        doctor_id=request.doctor_id,
    )


# ── Labels (FLOWS §3.4, decision 033) ────────────────────────────────────
def not_paid() -> AppError:
    return AppError(
        409,
        "not_paid",
        "Labels print once the request is paid, or once a manager allows pay later.",
    )


async def labels(claims: AccessClaims, request_id: UUID) -> LabelsOut:
    """Everything the labels show: one per container, with its barcode."""
    async with lab_transaction(claims.lab_id) as session:
        request = await repository.get(session, request_id)
        if request is None:
            raise request_not_found()
        if request.payment_status is PaymentStatus.AWAITING:
            raise not_paid()
        patient = await patients.patient_for_label(session, request.patient_id)
        containers = await _containers(session, request)
    return LabelsOut(
        lab_no=request.lab_no,
        priority=request.priority,
        created_at=request.created_at,
        patient_name=f"{patient.surname.upper()}, {patient.other_names}",
        sex=patient.sex.value,
        date_of_birth=patient.date_of_birth,
        dob_estimated=patient.dob_estimated,
        hospital_no=patient.hospital_no,
        labels=[
            LabelOut(
                barcode=c.barcode,
                barcode_image=code128_svg(c.barcode),
                section=c.section,
                specimen_name=c.specimen_name,
                container=c.container,
                tests=c.tests,
            )
            for c in containers
            if c.status is not SampleStatus.REJECTED  # its recollection gets the label
        ],
    )


async def labels_printed(
    claims: AccessClaims, request_id: UUID, key: str | None, client: "ClientInfo"
) -> dict[str, Any]:
    """A record that labels were printed (and how many), for the audit trail."""

    async def action() -> RequestOut:
        request = await repository.get(session, request_id)
        if request is None:
            raise request_not_found()
        if request.payment_status is PaymentStatus.AWAITING:
            raise not_paid()
        containers = await _containers(session, request)
        await _audit(
            session,
            claims,
            client,
            "request.labels_printed",
            request.id,
            {"labels": [c.barcode for c in containers]},
        )
        return await _out(session, request)

    fingerprint = request_hash(["labels_printed", str(request_id)])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    return result if isinstance(result, dict) else result.model_dump(mode="json")


async def request_ids_for_patient(session: AsyncSession, patient_id: UUID) -> list[UUID]:
    """Inside the caller's transaction: where to look for previous results."""
    return [r.id for r in await repository.for_patient(session, patient_id)]


@dataclass(frozen=True)
class ReportRequest:
    """What a result report says about the request (decision 041)."""

    lab_no: str
    patient_id: UUID
    doctor_name: str | None
    doctor_facility: str | None
    clinical_details: str | None


async def for_report(session: AsyncSession, request_id: UUID) -> ReportRequest:
    request = await repository.get(session, request_id)
    if request is None:
        raise request_not_found()
    doctor = await patients.doctor(session, request.doctor_id) if request.doctor_id else None
    return ReportRequest(
        lab_no=request.lab_no,
        patient_id=request.patient_id,
        doctor_name=doctor.name if doctor else None,
        doctor_facility=doctor.facility if doctor else None,
        clinical_details=request.clinical_details,
    )


# ── Front Desk's Home (PAGES 9, decision 053) ────────────────────────────
@dataclass(frozen=True)
class PaymentDue:
    id: UUID
    lab_no: str
    patient_id: UUID
    amount_kobo: int
    created_at: datetime


async def awaiting_payment(session: AsyncSession, limit: int) -> list[PaymentDue]:
    """Requests waiting for payment, oldest first."""
    return [
        PaymentDue(r.id, r.lab_no, r.patient_id, r.amount_kobo, r.created_at)
        for r in await repository.awaiting_payment(session, limit)
    ]


async def today_counts(session: AsyncSession, since: datetime) -> tuple[int, int]:
    """(requests made, kobo taken) since `since` (the lab's midnight)."""
    return await repository.today_counts(session, since)
