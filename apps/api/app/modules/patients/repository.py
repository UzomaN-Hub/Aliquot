from datetime import date
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.modules.patients.models import Doctor, Patient

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter.
SEARCH_LIMIT = 20


async def add(session: AsyncSession, patient: Patient) -> Patient:
    session.add(patient)
    await session.flush()
    await session.refresh(patient)  # the database fills search_name and timestamps
    return patient


async def get(session: AsyncSession, patient_id: UUID, *, lock: bool = False) -> Patient | None:
    query = select(Patient).where(Patient.id == patient_id)
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def recent(session: AsyncSession) -> list[Patient]:
    rows = await session.scalars(
        select(Patient).order_by(Patient.updated_at.desc()).limit(SEARCH_LIMIT)
    )
    return list(rows)


async def search_by_name(session: AsyncSession, text: str) -> list[Patient]:
    """Forgiving name search: a part of the name ("eze") or a near spelling ("ezeh",
    "adeyemi" for "adeyemmi"). `<%` is trigram word similarity, served by the GIN index;
    LIKE catches exact fragments too short to be similar."""
    needle = text.lower()
    score = func.word_similarity(needle, Patient.search_name)
    rows = await session.scalars(
        select(Patient)
        .where(
            or_(
                Patient.search_name.op("LIKE")(f"%{_escape_like(needle)}%"),
                Patient.search_name.op("%>")(needle),
            )
        )
        .order_by(score.desc(), Patient.surname, Patient.other_names)
        .limit(SEARCH_LIMIT)
    )
    return list(rows)


async def search_by_number(session: AsyncSession, digits: str, raw: str) -> list[Patient]:
    """Phone (starts with, in the stored digits form) or hospital number (exact or starts with)."""
    rows = await session.scalars(
        select(Patient)
        .where(
            or_(
                Patient.phone.startswith(digits, autoescape=True),
                func.lower(Patient.hospital_no).startswith(raw.lower(), autoescape=True),
            )
        )
        .order_by(Patient.surname, Patient.other_names)
        .limit(SEARCH_LIMIT)
    )
    return list(rows)


async def possible_duplicates(
    session: AsyncSession, *, search_name: str, date_of_birth: date, phone: str | None
) -> list[Patient]:
    """Same full name and birth date, or same phone (FLOWS.md §3)."""
    conditions: list[ColumnElement[bool]] = [
        (Patient.search_name == search_name) & (Patient.date_of_birth == date_of_birth)
    ]
    if phone:
        conditions.append(Patient.phone == phone)
    rows = await session.scalars(
        select(Patient).where(or_(*conditions)).order_by(Patient.created_at).limit(10)
    )
    return list(rows)


async def hospital_no_taken(
    session: AsyncSession, hospital_no: str, except_id: UUID | None = None
) -> bool:
    query = select(Patient.id).where(Patient.hospital_no == hospital_no)
    if except_id is not None:
        query = query.where(Patient.id != except_id)
    return await session.scalar(query) is not None


async def update_patient(
    session: AsyncSession, patient_id: UUID, values: dict[str, object]
) -> None:
    await session.execute(update(Patient).where(Patient.id == patient_id).values(**values))


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ── Doctors ──────────────────────────────────────────────────────────────
async def add_doctor(session: AsyncSession, doctor: Doctor) -> Doctor:
    session.add(doctor)
    await session.flush()
    await session.refresh(doctor)
    return doctor


async def get_doctor(session: AsyncSession, doctor_id: UUID) -> Doctor | None:
    return await session.get(Doctor, doctor_id)


async def search_doctors(session: AsyncSession, text: str | None) -> list[Doctor]:
    """By name or facility, forgiving like patient search; recent first when empty."""
    query = select(Doctor)
    if text:
        needle = text.lower()
        query = query.where(
            or_(
                Doctor.search_name.op("LIKE")(f"%{_escape_like(needle)}%"),
                Doctor.search_name.op("%>")(needle),
            )
        ).order_by(func.word_similarity(needle, Doctor.search_name).desc(), Doctor.name)
    else:
        query = query.order_by(Doctor.created_at.desc())
    return list(await session.scalars(query.limit(SEARCH_LIMIT)))


async def doctor_by_phone(session: AsyncSession, phone: str) -> Doctor | None:
    return await session.scalar(select(Doctor).where(Doctor.phone == phone).limit(1))


async def many(session: AsyncSession, patient_ids: list[UUID]) -> list[Patient]:
    if not patient_ids:
        return []
    return list(await session.scalars(select(Patient).where(Patient.id.in_(patient_ids))))
