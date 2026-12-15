"""Critical value alerts (FLOWS §6, decision 045).

A critical result (CH or CL) opens an alert the moment it is saved, in the same
transaction. If nobody acknowledges it in time (15 minutes by default, a lab setting),
it climbs a level: 1 the requesting doctor, 2 the section's Chief Scientists, 3 the
Manager. Acknowledging stops it, recording who, when and how. A value corrected so it
is no longer critical withdraws its alert. Nothing is deleted.

Until messages exist (Stage 10) nothing can reach a doctor, so alerts start at the
Chief Scientists; `_doctor_reachable` is where messaging switches level 1 on.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction, transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.alerts import repository
from app.modules.alerts.models import AlertLevel, AlertStatus, CriticalAlert
from app.modules.alerts.schemas import AlertDoctor, AlertOut, AlertsOut
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.outbox import service as outbox
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.samples import service as samples
from app.modules.staff import service as staff
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

CRITICAL_FLAGS: Final = frozenset({"CH", "CL"})
RECENT_DAYS: Final = 7


def _doctor_reachable(doctor_id: UUID | None) -> bool:
    """Can a message reach the requesting doctor? Not until WhatsApp/SMS exist
    (Stage 10), so alerts start with the Chief Scientists."""
    return False


# ── Raising and withdrawing (called by results, inside its transaction) ──
async def results_saved(
    session: AsyncSession,
    *,
    lab_id: UUID,
    actor_id: UUID,
    sample_id: UUID,
    section: Section,
    doctor_id: UUID | None,
    criticals: list[tuple[UUID, str]],
) -> None:
    """`criticals`: the sample's current critical results as (result id, code). New ones
    open an alert; open alerts whose result is no longer a current critical close."""
    now = datetime.now(UTC)
    existing = await repository.for_sample(session, sample_id)
    still_critical = {result_id for result_id, _ in criticals}
    for alert in existing:
        if alert.status is AlertStatus.OPEN and alert.result_id not in still_critical:
            alert.status = AlertStatus.WITHDRAWN
            alert.closed_at = now
            alert.next_escalation_at = None
            await audit.record(
                session,
                lab_id=lab_id,
                actor_type=ActorType.USER,
                actor_id=actor_id,
                action="alert.withdrawn",
                entity="sample",
                entity_id=sample_id,
                after={"alert_id": str(alert.id), "parameter": alert.parameter_code},
            )

    known = {a.result_id for a in existing}
    minutes = await tenants.escalation_minutes(session, lab_id)
    for result_id, code in criticals:
        if result_id in known:
            continue  # this value has its alert already
        level = AlertLevel.DOCTOR if _doctor_reachable(doctor_id) else AlertLevel.CHIEF
        alert = CriticalAlert(
            id=uuid7(),
            lab_id=lab_id,
            sample_id=sample_id,
            result_id=result_id,
            section=section,
            parameter_code=code,
            doctor_id=doctor_id,
            status=AlertStatus.OPEN,
            level=level,
            raised_at=now,
            next_escalation_at=now + timedelta(minutes=minutes),
        )
        await repository.add(session, alert)
        await audit.record(
            session,
            lab_id=lab_id,
            actor_type=ActorType.USER,
            actor_id=actor_id,
            action="alert.raised",
            entity="sample",
            entity_id=sample_id,
            after={"alert_id": str(alert.id), "parameter": code, "level": level},
        )
        await outbox.emit(session, lab_id, "alerts.raised", {"alert_id": str(alert.id)})


# ── Escalation (the worker, every minute) ────────────────────────────────
async def escalate_due(limit: int = 100) -> int:
    """Move every overdue open alert up a level. Safe to run twice: each alert is
    locked and re-checked before it moves."""
    async with transaction() as session:
        due = await repository.due(session, limit)
    moved = 0
    for alert_id, lab_id in due:
        async with lab_transaction(lab_id) as session:
            alert = await repository.get(session, alert_id, lock=True)
            now = datetime.now(UTC)
            if (
                alert is None
                or alert.status is not AlertStatus.OPEN
                or alert.next_escalation_at is None
                or alert.next_escalation_at > now
            ):
                continue
            alert.level = min(alert.level + 1, AlertLevel.MANAGER)
            minutes = await tenants.escalation_minutes(session, lab_id)
            alert.next_escalation_at = (
                now + timedelta(minutes=minutes) if alert.level < AlertLevel.MANAGER else None
            )
            await audit.record(
                session,
                lab_id=lab_id,
                actor_type=ActorType.SYSTEM,
                actor_id=None,
                action="alert.escalated",
                entity="sample",
                entity_id=alert.sample_id,
                after={"alert_id": str(alert.id), "level": alert.level},
            )
            await outbox.emit(session, lab_id, "alerts.escalated", {"alert_id": str(alert.id)})
            moved += 1
    return moved


# ── People: list and acknowledge ─────────────────────────────────────────
def _scope(claims: AccessClaims) -> list[Section] | None:
    """ROLES.md: the Manager sees every section; Chief Scientists their own; no one else."""
    if "manager" in claims.roles:
        return None
    if "chief_scientist" in claims.roles:
        return [Section(s) for s in claims.sections]
    raise AppError(403, "forbidden", "Critical alerts are for Chief Scientists and the Manager.")


def _reached_me(claims: AccessClaims, alert: CriticalAlert) -> bool:
    if "chief_scientist" in claims.roles and alert.section.value in claims.sections:
        return alert.level >= AlertLevel.CHIEF
    return "manager" in claims.roles and alert.level >= AlertLevel.MANAGER


async def list_alerts(claims: AccessClaims) -> AlertsOut:
    sections = _scope(claims)
    async with lab_transaction(claims.lab_id) as session:
        open_ = await repository.open_alerts(session, sections)
        since = datetime.now(UTC) - timedelta(days=RECENT_DAYS)
        recent = await repository.closed_since(session, sections, since)
        out = await _out(session, open_ + recent)
    return AlertsOut(
        open=out[: len(open_)],
        recent=out[len(open_) :],
        needs_you=sum(1 for a in open_ if _reached_me(claims, a)),
    )


async def acknowledge(
    claims: AccessClaims, alert_id: UUID, how: str, key: str | None, client: "ClientInfo"
) -> AlertOut | dict[str, Any]:
    sections = _scope(claims)

    async def action() -> AlertOut:
        alert = await repository.get(session, alert_id, lock=True)
        if alert is None or (sections is not None and alert.section not in sections):
            raise AppError(404, "alert_not_found", "We couldn't find that alert.")
        if alert.status is not AlertStatus.OPEN:
            raise AppError(409, "alert_closed", "This alert is already closed.")
        now = datetime.now(UTC)
        alert.status = AlertStatus.ACKNOWLEDGED
        alert.acknowledged_at = now
        alert.acknowledged_by = claims.user_id
        alert.acknowledged_how = how.strip()
        alert.closed_at = now
        alert.next_escalation_at = None
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="alert.acknowledged",
            entity="sample",
            entity_id=alert.sample_id,
            after={"alert_id": str(alert.id), "level": alert.level, "how": alert.acknowledged_how},
            ip=client.ip,
        )
        return (await _out(session, [alert]))[0]

    fingerprint = request_hash(["acknowledge", str(alert_id), how])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def _out(session: AsyncSession, alerts: list[CriticalAlert]) -> list[AlertOut]:
    """Everything the page shows, gathered through each module's service."""
    from app.modules.results import service as results  # imported here: results imports alerts

    if not alerts:
        return []
    found = await samples.alert_samples(session, [a.sample_id for a in alerts])
    requests_by_id = await requests.for_bench_many(session, [s.request_id for s in found.values()])
    people = await patients.patients_for_bench(
        session, [r.patient_id for r in requests_by_id.values()]
    )
    values = await results.alert_values(session, [a.result_id for a in alerts])
    names = await staff.names(session, [a.acknowledged_by for a in alerts if a.acknowledged_by])
    doctors: dict[UUID, AlertDoctor] = {}
    for doctor_id in {a.doctor_id for a in alerts if a.doctor_id}:
        doctor = await patients.doctor(session, doctor_id)
        if doctor:
            doctors[doctor_id] = AlertDoctor(
                name=doctor.name, phone=doctor.phone, facility=doctor.facility
            )

    out = []
    for a in alerts:
        sample = found[a.sample_id]
        request = requests_by_id[sample.request_id]
        person = people[request.patient_id]
        value = values[a.result_id]
        out.append(
            AlertOut(
                id=a.id,
                sample_id=a.sample_id,
                barcode=sample.barcode,
                section=a.section,
                lab_no=request.lab_no,
                patient_name=f"{person.surname.upper()}, {person.other_names}",
                parameter=value.name,
                value=value.value,
                unit=value.unit,
                flag=value.flag,
                doctor=doctors.get(a.doctor_id) if a.doctor_id else None,
                status=a.status.value,
                level=a.level,
                raised_at=a.raised_at,
                next_escalation_at=a.next_escalation_at,
                acknowledged_at=a.acknowledged_at,
                acknowledged_by=names.get(a.acknowledged_by) if a.acknowledged_by else None,
                acknowledged_how=a.acknowledged_how,
            )
        )
    return out


# ── The lab statement (decision 060) ─────────────────────────────────────
@dataclass(frozen=True)
class StatementAlert:
    sample_id: UUID
    section: Section
    parameter: str
    status: str  # open, acknowledged or withdrawn


async def for_statement(
    session: AsyncSession, since: datetime, until: datetime, sections: list[Section]
) -> list[StatementAlert]:
    return [
        StatementAlert(a.sample_id, a.section, a.parameter_code, a.status.value)
        for a in await repository.raised_between(session, since, until, sections)
    ]
