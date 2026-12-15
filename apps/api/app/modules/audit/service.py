"""Audit: an append-only record of who changed what.

Called by other modules INSIDE their own transaction, so the change and its audit
entry commit together or not at all (CLAUDE.md "Clinical correctness").
Never put patient names, phone numbers or result values in `before`/`after`
summaries meant for logs; the audit table itself is clinical-grade storage.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import repository
from app.modules.audit.describe import describe
from app.modules.audit.models import ActorType as ActorType  # re-exported for other modules
from app.modules.audit.models import AuditEntry
from app.modules.audit.schemas import AuditItem, AuditPage, AuditQuery


async def record(
    session: AsyncSession,
    *,
    lab_id: UUID | None,
    actor_type: ActorType,
    actor_id: UUID | None,
    action: str,
    entity: str,
    entity_id: UUID | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    # A plain INSERT with no RETURNING: writers (the console role included) may add to
    # the log without being able to read it back.
    await session.flush()  # earlier changes in this unit of work land first
    await session.execute(
        insert(AuditEntry).values(
            id=uuid7(),
            at=datetime.now(UTC),  # set here, so nothing has to be read back
            lab_id=lab_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            before=before,
            after=after,
            ip=ip,
        )
    )


async def count_since(
    session: AsyncSession,
    *,
    action: str,
    ip: str | None,
    since: datetime,
    email: str | None = None,
) -> int:
    """How many `action` entries from this IP (and email) since `since`, in this lab.
    Used by sign-in rate limits when Redis is unavailable (decision 026)."""
    return await repository.count_since(session, action=action, ip=ip, since=since, email=email)


# ── The audit log screen (PAGES 34, ROLES "View audit log", decision 044) ─
AREAS: Final[dict[str, tuple[str, ...]]] = {
    "results": ("result.", "report.", "result_link.", "alert.", "micro_work."),
    "samples": ("sample.",),
    "front_desk": ("patient.", "request.", "doctor."),
    "staff": ("staff.", "auth."),
    "catalogue": ("catalogue.", "lab.", "micro."),
    "statements": ("statement.",),
}
_BENCH_AREAS: Final = ("results", "samples")  # what a Chief Scientist may see
PAGE_SIZE: Final = 50

# Plain words for what happened. Anything not listed is shown from its code.
ACTION_LABELS: Final[dict[str, str]] = {
    "auth.sign_in": "Signed in",
    "auth.sign_in_failed": "Sign-in failed (wrong password)",
    "auth.sign_in_blocked": "Sign-in blocked (too many tries)",
    "auth.sign_in_recovery_code": "Signed in with a recovery code",
    "auth.sign_out": "Signed out",
    "auth.code_failed": "Wrong two-step code",
    "auth.recovery_code_failed": "Wrong recovery code",
    "auth.refresh_token_reused": "Old session reused: all sessions ended",
    "auth.2fa_enabled": "Two-step sign-in set up",
    "auth.password_set.invite": "Set a password from an invite",
    "auth.password_set.reset": "Reset their password",
    "staff.invited": "Invited a staff member",
    "staff.invite_resent": "Sent an invite again",
    "staff.updated": "Changed a staff member's roles or sections",
    "staff.deactivated": "Deactivated a staff member",
    "staff.reactivated": "Reactivated a staff member",
    "catalogue.defaults_loaded": "Loaded the default tests",
    "catalogue.test_added": "Added a test",
    "catalogue.test_updated": "Changed a test",
    "catalogue.parameter_added": "Added a parameter",
    "catalogue.parameter_updated": "Changed a parameter",
    "catalogue.ranges_replaced": "Changed reference ranges",
    "patient.registered": "Registered a patient",
    "patient.updated": "Corrected a patient's details",
    "doctor.added": "Added a doctor",
    "request.created": "Created a request",
    "request.paid": "Recorded a payment",
    "request.pay_later": "Approved pay later",
    "request.labels_printed": "Printed labels",
    "sample.collected": "Marked a sample collected",
    "sample.received": "Received a sample",
    "sample.rejected": "Rejected a sample",
    "result.entered": "Entered results",
    "result.released": "Verified and released results",
    "result.sent_back": "Sent results back to the bench",
    "result.amended": "Amended released results",
    "report.generated": "Made the PDF report",
    "report.opened": "Opened a report",
    "result_link.created": "Made a patient result link",
    "result_link.opened": "Patient opened their results",
    "result_link.wrong_digits": "Wrong phone digits on a result link",
    "result_link.locked": "Result link paused (5 wrong tries)",
    "result_link.blocked": "Result link stopped (10 wrong tries)",
    "alert.raised": "Critical alert raised",
    "alert.escalated": "Critical alert moved up a level",
    "alert.acknowledged": "Critical alert acknowledged",
    "alert.withdrawn": "Critical alert withdrawn (value corrected)",
    "catalogue.specimen_updated": "Renamed a specimen or container",
    "lab.settings_updated": "Changed the lab's settings",
    "lab.logo_changed": "Changed the logo",
    "lab.logo_removed": "Removed the logo",
    "lab.landing_updated": "Changed the lab's landing page",
    "lab.background_changed": "Changed the landing page picture",
    "lab.background_removed": "Removed the landing page picture",
    "micro.lists_loaded": "Loaded the default organisms and antibiotics",
    "micro.organism_added": "Added an organism",
    "micro.organism_updated": "Changed an organism",
    "micro.antibiotic_added": "Added an antibiotic",
    "micro.antibiotic_updated": "Changed an antibiotic",
    "micro.panel_added": "Added an antibiotic panel",
    "micro.panel_updated": "Changed an antibiotic panel",
    "micro_work.saved": "Saved microbiology work",
    "micro_work.preliminary_released": "Sent a preliminary microbiology report",
    "micro_work.released": "Verified and released microbiology results",
    "micro_work.amended": "Amended microbiology results",
    "statement.requested": "Asked for a lab statement",
    "statement.ready": "Lab statement made",
    "statement.viewed": "Viewed a lab statement",
    "statement.downloaded": "Downloaded a lab statement",
}


def _label(action: str) -> str:
    return ACTION_LABELS.get(action) or action.replace("_", " ").replace(".", ": ").capitalize()


def _cursor(entry: AuditEntry) -> str:
    return f"{entry.at.isoformat()}|{entry.id}"


def _parse_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if not cursor:
        return None
    try:
        at, entry_id = cursor.split("|", 1)
        return datetime.fromisoformat(at), UUID(entry_id)
    except ValueError as error:
        raise AppError(422, "bad_cursor", "That page link is broken. Start again.") from error


async def browse(claims: AccessClaims, query: AuditQuery) -> AuditPage:
    """Who did what, newest first. The Manager sees the whole lab; a Chief Scientist
    sees results and samples of their own sections (ROLES.md)."""
    from app.modules.samples import service as samples  # imported here: samples imports audit
    from app.modules.staff import service as staff
    from app.modules.tenants import service as tenants

    manager = "manager" in claims.roles
    chief = "chief_scientist" in claims.roles
    if not (manager or chief):
        raise AppError(403, "forbidden", "The audit log is for the Manager and Chief Scientists.")
    areas = (query.area,) if query.area else (() if manager else _BENCH_AREAS)
    if not manager and any(a not in _BENCH_AREAS for a in areas):
        raise AppError(403, "forbidden", "Chief Scientists see results and samples only.")
    prefixes = tuple(p for a in areas for p in AREAS[a])

    async with lab_transaction(claims.lab_id) as session:
        zone = await tenants.lab_timezone(session, claims.lab_id)
        since = _day_start(query.date_from, zone)
        until = _day_start(query.date_to + timedelta(days=1), zone) if query.date_to else None
        entity_id = None
        if query.barcode:
            entity_id = await samples.id_for_barcode(session, query.barcode)
            if entity_id is None:
                return AuditPage(items=[], next_cursor=None)
        entity = "sample" if (entity_id or not manager) else None

        rows, next_cursor = await _rows(
            session,
            claims,
            manager=manager,
            prefixes=prefixes,
            entity=entity,
            entity_id=entity_id,
            actor_id=query.person,
            since=since,
            until=until,
            after=_parse_cursor(query.cursor),
        )
        labels = await samples.audit_labels(
            session, [e.entity_id for e in rows if e.entity == "sample" and e.entity_id]
        )
        kept = [(e, labels[e.entity_id][0] if e.entity_id in labels else None) for e in rows]

        people = await staff.names(
            session, [e.actor_id for e, _ in kept if e.actor_id and e.actor_type is ActorType.USER]
        )
        user_items = await staff.names(
            session, [e.entity_id for e, _ in kept if e.entity == "user" and e.entity_id]
        )
        items = [
            AuditItem(
                id=e.id,
                at=e.at,
                who=_who(e, people),
                action=e.action,
                what=_label(e.action),
                entity=e.entity,
                item=barcode or (user_items.get(e.entity_id) if e.entity_id else None),
                # A Chief Scientist sees what was done, not what it replaced (ROLES.md).
                details=describe(e.action, e.before if manager else None, e.after, zone),
                ip=str(e.ip) if manager and e.ip is not None else None,
            )
            for e, barcode in kept
        ]
        return AuditPage(items=items, next_cursor=next_cursor)


def _who(entry: AuditEntry, people: dict[UUID, str]) -> str:
    if entry.actor_type is ActorType.USER and entry.actor_id:
        return people.get(entry.actor_id, "A former staff member")
    return {
        ActorType.SYSTEM: "System",
        ActorType.PLATFORM_ADMIN: "Platform support",
        ActorType.DOCTOR_LINK: "Doctor (by link)",
        ActorType.PATIENT_LINK: "Patient (by link)",
    }.get(entry.actor_type, "Someone")


def _day_start(day: date | None, zone: ZoneInfo) -> datetime | None:
    if day is None:
        return None
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)


async def _rows(
    session: AsyncSession,
    claims: AccessClaims,
    *,
    manager: bool,
    after: tuple[datetime, UUID] | None,
    **filters: Any,
) -> tuple[list[AuditEntry], str | None]:
    """One page of entries and the cursor for the next. The Manager's page is one
    query. A Chief Scientist's rows are kept only for their sections, which the samples
    module knows, so rows are read in batches of 200 until the page fills (10 at most)."""
    from app.modules.samples import service as samples  # imported here: samples imports audit

    if manager:
        batch = await repository.page(session, after=after, limit=PAGE_SIZE + 1, **filters)
        page = batch[:PAGE_SIZE]
        return page, _cursor(page[-1]) if len(batch) > PAGE_SIZE else None

    kept: list[AuditEntry] = []
    for _ in range(10):
        batch = await repository.page(session, after=after, limit=200, **filters)
        sections = await samples.audit_labels(session, [e.entity_id for e in batch if e.entity_id])
        for entry in batch:
            found = sections.get(entry.entity_id) if entry.entity_id else None
            if found is not None and found[1].value in claims.sections:
                kept.append(entry)
                if len(kept) == PAGE_SIZE:
                    return kept, _cursor(entry)
        if len(batch) < 200:
            return kept, None
        after = (batch[-1].at, batch[-1].id)
    return kept, _cursor(batch[-1])  # more may exist past what we read
