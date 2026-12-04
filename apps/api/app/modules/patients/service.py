"""Patients (PAGES 12-14, FLOWS §3, decision 029).

Front Desk registers and edits patients (ROLES.md); everyone signed in can look one
up. Search terms and patient details travel in request bodies, never URLs, and never
reach the logs. Every change is audited (before/after) in the same transaction.
"""

import calendar
import re
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.patients import repository
from app.modules.patients.models import Doctor, Patient
from app.modules.patients.schemas import (
    AddDoctorRequest,
    DoctorOut,
    DuplicateCheckRequest,
    PatientOut,
    RegisterRequest,
    UpdatePatientRequest,
)
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo


def patient_not_found() -> AppError:
    return AppError(404, "patient_not_found", "We couldn't find that patient.")


def hospital_no_taken() -> AppError:
    return AppError(
        409, "hospital_no_taken", "Another patient already has that hospital number.", "hospital_no"
    )


def possible_duplicate() -> AppError:
    return AppError(
        409,
        "possible_duplicate",
        "This may be a patient you already have (same name and birth date, or same phone). "
        "Check the matches before registering someone new.",
    )


# ── Small rules ──────────────────────────────────────────────────────────
def normalise_phone(raw: str | None) -> str | None:
    """One stored form, digits with country code: "0803 123 4567", "+234 803 123 4567"
    and "2348031234567" are the same phone. Nigerian numbers default to +234."""
    if raw is None or not raw.strip():
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits.startswith("0"):
        digits = "234" + digits[1:]
    if not 8 <= len(digits) <= 15:
        raise AppError(422, "phone_invalid", "Enter a phone number like 0803 123 4567.", "phone")
    return digits


def birth_date(
    given: date | None, age_value: int | None, age_unit: str, today: date
) -> tuple[date, bool]:
    """(date of birth, estimated?). An age becomes an estimated birth date: that's what
    reference ranges need, and the record says it was estimated."""
    if given is not None:
        if given > today:
            raise AppError(
                422, "dob_in_future", "The date of birth can't be in the future.", "date_of_birth"
            )
        return given, False
    value = age_value or 0
    if age_unit == "days":
        return today - timedelta(days=value), True
    months = value * 12 if age_unit == "years" else value
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    month += 1
    # 29 Feb or 31st in a shorter month: the last day of that month.
    day = min(today.day, calendar.monthrange(year, month)[1])
    return date(year, month, day), True


def _json(values: dict[str, Any]) -> dict[str, Any]:
    """Dates and enums as plain JSON for the audit log."""
    return {
        k: v.isoformat() if isinstance(v, date) else getattr(v, "value", v)
        for k, v in values.items()
    }


def _clean(text: str) -> str:
    return " ".join(text.split())


def _out(patient: Patient) -> PatientOut:
    return PatientOut.model_validate(patient, from_attributes=True)


async def _today(session: AsyncSession, claims: AccessClaims) -> date:
    return datetime.now(await tenants.lab_timezone(session, claims.lab_id)).date()


async def _audit(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    action: str,
    patient_id: UUID,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    await audit.record(
        session,
        lab_id=claims.lab_id,
        actor_type=ActorType.USER,
        actor_id=claims.user_id,
        action=action,
        entity="patient",
        entity_id=patient_id,
        before=before,
        after=after,
        ip=client.ip,
    )


# ── Reading ──────────────────────────────────────────────────────────────
async def search(claims: AccessClaims, query: str) -> list[PatientOut]:
    """Phone and hospital number matches first (when the query has digits), then names
    (when it has letters). "TVN-0002" is tried both ways; "0803 123" only as a number."""
    text = _clean(query)
    digits = re.sub(r"\D", "", text)
    found: dict[UUID, Patient] = {}
    async with lab_transaction(claims.lab_id) as session:
        if len(digits) >= 3:
            phone = "234" + digits[1:] if digits.startswith("0") else digits
            for patient in await repository.search_by_number(session, phone, text):
                found.setdefault(patient.id, patient)
        if re.search(r"[^\W\d_]", text):  # any letter
            for patient in await repository.search_by_name(session, text):
                found.setdefault(patient.id, patient)
    return [_out(p) for p in list(found.values())[: repository.SEARCH_LIMIT]]


async def recent(claims: AccessClaims) -> list[PatientOut]:
    async with lab_transaction(claims.lab_id) as session:
        return [_out(p) for p in await repository.recent(session)]


async def get(claims: AccessClaims, patient_id: UUID) -> PatientOut:
    async with lab_transaction(claims.lab_id) as session:
        patient = await repository.get(session, patient_id)
        if patient is None:
            raise patient_not_found()
        return _out(patient)


async def duplicates(claims: AccessClaims, body: DuplicateCheckRequest) -> list[PatientOut]:
    """Patients who may be this person: shown before registering (FLOWS.md §3)."""
    async with lab_transaction(claims.lab_id) as session:
        dob, _ = birth_date(
            body.date_of_birth, body.age_value, body.age_unit, await _today(session, claims)
        )
        rows = await _duplicates(session, body.surname, body.other_names, dob, body.phone)
    return [_out(p) for p in rows]


async def _duplicates(
    session: AsyncSession, surname: str, other_names: str, dob: date, phone: str | None
) -> list[Patient]:
    return await repository.possible_duplicates(
        session,
        search_name=f"{_clean(surname)} {_clean(other_names)}".lower(),
        date_of_birth=dob,
        phone=normalise_phone(phone),
    )


# ── Registering and editing (Front Desk) ─────────────────────────────────
async def register(
    claims: AccessClaims, body: RegisterRequest, key: str | None, client: "ClientInfo"
) -> PatientOut | dict[str, Any]:
    phone = normalise_phone(body.phone)
    hospital_no = _clean(body.hospital_no) if body.hospital_no else None

    async def action() -> PatientOut:
        dob, estimated = birth_date(
            body.date_of_birth, body.age_value, body.age_unit, await _today(session, claims)
        )
        if not body.confirm_new and await _duplicates(
            session, body.surname, body.other_names, dob, body.phone
        ):
            raise possible_duplicate()
        if hospital_no and await repository.hospital_no_taken(session, hospital_no):
            raise hospital_no_taken()
        patient = await repository.add(
            session,
            Patient(
                id=uuid7(),
                lab_id=claims.lab_id,
                hospital_no=hospital_no,
                surname=_clean(body.surname),
                other_names=_clean(body.other_names),
                sex=body.sex,
                date_of_birth=dob,
                dob_estimated=estimated,
                phone=phone,
                email=body.email.strip().lower() if body.email else None,
                address=body.address.strip() if body.address else None,
                created_by=claims.user_id,
                updated_by=claims.user_id,
            ),
        )
        await _audit(
            session,
            claims,
            client,
            "patient.registered",
            patient.id,
            after={"confirmed_not_duplicate": body.confirm_new},
        )
        return _out(patient)

    fingerprint = request_hash(["register", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:  # the same hospital number at the same moment
            raise hospital_no_taken() from error


async def update(
    claims: AccessClaims,
    patient_id: UUID,
    body: UpdatePatientRequest,
    key: str | None,
    client: "ClientInfo",
) -> PatientOut | dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    if "phone" in changes:
        changes["phone"] = normalise_phone(changes["phone"])
    for name in ("surname", "other_names", "hospital_no", "address"):
        if isinstance(changes.get(name), str):
            changes[name] = _clean(changes[name]) or None
    if isinstance(changes.get("email"), str):
        changes["email"] = changes["email"].strip().lower() or None

    async def action() -> PatientOut:
        patient = await repository.get(session, patient_id, lock=True)
        if patient is None:
            raise patient_not_found()
        today = await _today(session, claims)
        if "date_of_birth" in changes:
            if changes["date_of_birth"] is None:
                changes.pop("date_of_birth")
            else:
                birth_date(changes["date_of_birth"], None, "years", today)  # not in the future
                changes["dob_estimated"] = False
        if changes.get("hospital_no") and await repository.hospital_no_taken(
            session, changes["hospital_no"], except_id=patient_id
        ):
            raise hospital_no_taken()
        before = {k: getattr(patient, k) for k in changes if getattr(patient, k) != changes[k]}
        after = {k: changes[k] for k in before}
        if after:
            await repository.update_patient(
                session, patient_id, after | {"updated_by": claims.user_id}
            )
            # The audit log is clinical-grade storage (audit/service.py): it keeps who
            # changed what from what. A changed sex or birth date changes which
            # reference range applies, so the old value matters.
            await _audit(
                session,
                claims,
                client,
                "patient.updated",
                patient_id,
                before=_json(before),
                after=_json(after),
            )
        await session.refresh(patient)
        return _out(patient)

    fingerprint = request_hash(
        ["update", str(patient_id), body.model_dump(mode="json", exclude_unset=True)]
    )
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:
            raise hospital_no_taken() from error


# ── Doctors (FLOWS §3: pick or add with phone) ───────────────────────────
def _doctor_out(doctor: Doctor) -> DoctorOut:
    return DoctorOut.model_validate(doctor, from_attributes=True)


async def search_doctors(claims: AccessClaims, query: str) -> list[DoctorOut]:
    async with lab_transaction(claims.lab_id) as session:
        rows = await repository.search_doctors(session, _clean(query) or None)
    return [_doctor_out(d) for d in rows]


async def add_doctor(
    claims: AccessClaims, body: AddDoctorRequest, key: str | None, client: "ClientInfo"
) -> DoctorOut | dict[str, Any]:
    """Front Desk adds a referring doctor. The same phone means the same doctor: that
    one is returned instead of a second copy."""
    phone = normalise_phone(body.phone)

    async def action() -> DoctorOut:
        if phone and (existing := await repository.doctor_by_phone(session, phone)):
            return _doctor_out(existing)
        doctor = await repository.add_doctor(
            session,
            Doctor(
                id=uuid7(),
                lab_id=claims.lab_id,
                name=_clean(body.name),
                phone=phone,
                facility=_clean(body.facility) or None if body.facility else None,
                ward_or_clinic=_clean(body.ward_or_clinic) or None if body.ward_or_clinic else None,
                created_by=claims.user_id,
            ),
        )
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="doctor.added",
            entity="doctor",
            entity_id=doctor.id,
            after={"name": doctor.name, "facility": doctor.facility},
            ip=client.ip,
        )
        return _doctor_out(doctor)

    fingerprint = request_hash(["doctor", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


# ── Used by requests (inside their transaction) ──────────────────────────
async def patient_exists(session: AsyncSession, patient_id: UUID) -> bool:
    return await repository.get(session, patient_id) is not None


async def doctor(session: AsyncSession, doctor_id: UUID) -> DoctorOut | None:
    found = await repository.get_doctor(session, doctor_id)
    return _doctor_out(found) if found else None


async def patient_for_label(session: AsyncSession, patient_id: UUID) -> PatientOut:
    found = await repository.get(session, patient_id)
    if found is None:
        raise patient_not_found()
    return _out(found)


async def patients_for_bench(
    session: AsyncSession, patient_ids: list[UUID]
) -> dict[UUID, PatientOut]:
    """Several patients at once, inside the caller's transaction (the worklist)."""
    return {p.id: _out(p) for p in await repository.many(session, list(set(patient_ids)))}
