"""Requests (PAGES 15-16, FLOWS §3, decision 031).

Front Desk makes a request and records payment; a Manager may allow "pay later";
everyone signed in can read one (scientists need the clinical details). Prices are
copied onto the request when it's made. Every change is audited and idempotent.
"""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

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
from app.modules.requests.models import LabRequest, PaymentStatus, RequestItem
from app.modules.requests.schemas import (
    CreateRequest,
    DoctorRef,
    PaymentRequest,
    RequestItemOut,
    RequestOut,
)
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo


def request_not_found() -> AppError:
    return AppError(404, "request_not_found", "We couldn't find that request.")


async def _out(session: AsyncSession, request: LabRequest) -> RequestOut:
    doctor = await patients.doctor(session, request.doctor_id) if request.doctor_id else None
    items = (await repository.items(session, [request.id]))[request.id]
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
