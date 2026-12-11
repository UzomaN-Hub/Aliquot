"""Lab statements (Stage 15, PAGES 33, decision 060).

The Manager's record of what the lab did in a period, for audits and when the law asks:
samples received, rejected (and why) and released, tests released, turnaround, and
critical results, per section. A *detailed* statement adds one line per sample with the
patient. Uzoma's rules (6 Dec 2026):

- the Manager's authenticator code to make one, and again to download it;
- it is read on screen in the app (watermarked with the reader's name and the time);
- a download needs a written reason, kept in the audit log;
- no email, ever.

It is made by the worker (a busy month is thousands of rows): the request only records
what was asked, then the worker gathers the data, writes the PDF and stores both.
"""

import asyncio
import hashlib
import logging
import statistics
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final
from uuid import UUID

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.alerts import service as alerts
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.auth import service as auth
from app.modules.delivery import pdf
from app.modules.outbox import service as outbox
from app.modules.outbox.service import Event, EventError
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.samples import service as samples
from app.modules.staff import service as staff
from app.modules.statements import repository
from app.modules.statements.models import Statement, StatementKind, StatementStatus
from app.modules.statements.schemas import (
    DownloadRequest,
    StatementOut,
    StatementRequest,
    StatementView,
)
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

log = logging.getLogger(__name__)

REJECTION_WORDS: Final[dict[str, str]] = {
    "haemolysed": "Haemolysed",
    "clotted": "Clotted",
    "insufficient": "Insufficient volume",
    "wrong_container": "Wrong container",
    "unlabelled": "Unlabelled or mislabelled",
    "other": "Other",
}


def _manager(claims: AccessClaims) -> None:
    if "manager" not in claims.roles:
        raise AppError(403, "forbidden", "Lab statements are for the Manager.")


def _not_found() -> AppError:
    return AppError(404, "not_found", "We couldn't find that statement.")


def _out(row: Statement, names: dict[UUID, str]) -> StatementOut:
    return StatementOut(
        id=row.id,
        kind=row.kind.value,
        period_from=row.period_from,
        period_to=row.period_to,
        sections=row.sections,
        status=row.status.value,
        requested_by=names.get(row.requested_by, "A former staff member"),
        requested_at=row.requested_at,
        ready_at=row.ready_at,
    )


# ── Asking for one, and listing them ─────────────────────────────────────
async def request_statement(
    claims: AccessClaims, body: StatementRequest, client: "ClientInfo"
) -> StatementOut:
    """The code first; then what was asked is recorded and the worker makes it. The
    authenticator code works once, so a repeated request is refused, not duplicated."""
    _manager(claims)
    error: AppError | None = None
    out: StatementOut | None = None
    async with lab_transaction(claims.lab_id) as session:
        error = await auth.confirm_code(session, claims, body.code, client)
        if error is None:
            enabled = set(await tenants.enabled_sections(session, claims.lab_id))
            if not set(body.sections) <= enabled:
                error = AppError(422, "section_off", "Pick sections your lab has switched on.")
        if error is None:
            row = Statement(
                id=uuid7(),
                lab_id=claims.lab_id,
                kind=StatementKind(body.kind),
                period_from=body.period_from,
                period_to=body.period_to,
                sections=sorted(set(body.sections)),
                requested_by=claims.user_id,
            )
            await repository.add(session, row)
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="statement.requested",
                entity="statement",
                entity_id=row.id,
                after={
                    "kind": body.kind,
                    "period_from": body.period_from.isoformat(),
                    "period_to": body.period_to.isoformat(),
                    "sections": [s.value for s in row.sections],
                },
                ip=client.ip,
            )
            await outbox.emit(
                session, claims.lab_id, "statement.requested", {"statement_id": str(row.id)}
            )
            out = _out(row, await staff.names(session, [claims.user_id]))
    if error is not None:
        raise error  # after the commit, so a wrong code is counted
    await outbox.nudge()
    if out is None:  # can't happen: set whenever there was no error
        raise AppError(500, "internal", "Something went wrong. Try again.")
    return out


async def list_statements(claims: AccessClaims) -> list[StatementOut]:
    _manager(claims)
    async with lab_transaction(claims.lab_id) as session:
        rows = await repository.recent(session)
        names = await staff.names(session, [r.requested_by for r in rows])
        return [_out(r, names) for r in rows]


# ── Reading it on screen, and downloading it ─────────────────────────────
async def view(claims: AccessClaims, statement_id: UUID, client: "ClientInfo") -> StatementView:
    """On screen in the app; every opening of a ready statement is audited."""
    _manager(claims)
    now = datetime.now(UTC)
    async with lab_transaction(claims.lab_id) as session:
        row = await repository.get(session, statement_id)
        if row is None:
            raise _not_found()
        names = await staff.names(session, [row.requested_by, claims.user_id])
        if row.status is StatementStatus.READY:
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="statement.viewed",
                entity="statement",
                entity_id=row.id,
                ip=client.ip,
            )
        return StatementView(
            **_out(row, names).model_dump(),
            data=row.data if row.status is StatementStatus.READY else None,
            viewer=names.get(claims.user_id, "Manager"),
            viewed_at=now,
        )


async def download(
    claims: AccessClaims, statement_id: UUID, body: DownloadRequest, client: "ClientInfo"
) -> tuple[bytes, str]:
    """The PDF leaves the system only with the code again and a written reason, both
    kept in the audit log (Uzoma's rule; the terms will say so too)."""
    _manager(claims)
    error: AppError | None = None
    key = sha = name = None
    async with lab_transaction(claims.lab_id) as session:
        error = await auth.confirm_code(session, claims, body.code, client)
        row = await repository.get(session, statement_id) if error is None else None
        if error is None and row is None:
            error = _not_found()
        elif error is None and row is not None and row.status is not StatementStatus.READY:
            error = AppError(409, "not_ready", "This statement is still being made.")
        elif error is None and row is not None:
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="statement.downloaded",
                entity="statement",
                entity_id=row.id,
                after={"reason": body.reason.strip()},
                ip=client.ip,
            )
            slug = await tenants.lab_slug(session, claims.lab_id)
            key, sha = row.pdf_key, row.pdf_sha256
            name = f"{slug}-statement-{row.period_from}-to-{row.period_to}.pdf"
    if error is not None:
        raise error
    if key is None or name is None:
        raise _not_found()
    try:
        document = await storage.get(key)
    except storage.StorageError as failure:
        raise AppError(404, "not_found", "The statement's file isn't available.") from failure
    if hashlib.sha256(document).hexdigest() != sha:
        log.error("Statement PDF fingerprint mismatch")
        raise AppError(409, "file_changed", "The stored file doesn't match. Contact support.")
    return document, name


# ── Making it (outbox handler, inside the lab's RLS) ─────────────────────
async def build(session: AsyncSession, event: Event) -> None:
    """Gather the period's work, write the PDF, store both. Safe to run twice: a ready
    statement is left as it is."""
    row = await repository.get(session, UUID(event.payload["statement_id"]), lock=True)
    if row is None or row.status is StatementStatus.READY:
        return
    zone = await tenants.lab_timezone(session, event.lab_id)
    since = datetime.combine(row.period_from, time.min, tzinfo=zone).astimezone(UTC)
    until = datetime.combine(row.period_to + timedelta(days=1), time.min, tzinfo=zone).astimezone(
        UTC
    )
    found = await samples.for_statement(session, since, until, row.sections)
    info = await requests.for_bench_many(session, [s.request_id for s in found])
    people = await patients.patients_for_bench(session, [r.patient_id for r in info.values()])
    raised = await alerts.for_statement(session, since, until, row.sections)
    data = summarise(
        kind=row.kind,
        period=(row.period_from, row.period_to),
        sections=row.sections,
        found=found,
        info=info,
        people=people,
        raised=raised,
    )
    lab = await tenants.letterhead(session, event.lab_id)
    requester = (await staff.names(session, [row.requested_by])).get(row.requested_by, "")
    now = datetime.now(UTC)
    html = render(data, lab_name=lab.name, requester=requester, made_at=now, zone=zone)
    try:
        document = await asyncio.to_thread(pdf.html_to_pdf, html)
    except pdf.PdfEngineMissing as error:
        raise EventError(str(error)) from error
    key = f"labs/{event.lab_id}/statements/{row.id}.pdf"
    try:
        await storage.put(key, document, "application/pdf")
    except storage.StorageError as error:
        raise EventError(str(error)) from error
    row.data, row.pdf_key = data, key
    row.pdf_sha256 = hashlib.sha256(document).hexdigest()
    row.status, row.ready_at = StatementStatus.READY, now
    await session.flush()
    await audit.record(
        session,
        lab_id=event.lab_id,
        actor_type=ActorType.SYSTEM,
        actor_id=None,
        action="statement.ready",
        entity="statement",
        entity_id=row.id,
        after={"samples": len(found), "sha256": row.pdf_sha256},
    )


# ── What it says (pure: tested without a database or the PDF engine) ─────
SECTION_WORDS: Final = {
    Section.CHEM_PATH: "Chemical Pathology",
    Section.HAEMATOLOGY: "Haematology",
    Section.MICROBIOLOGY: "Medical Microbiology",
}


def _age(born: date, on: date) -> str:
    years = on.year - born.year - ((on.month, on.day) < (born.month, born.day))
    if years >= 2:
        return f"{years} y"
    months = (on.year - born.year) * 12 + on.month - born.month - (on.day < born.day)
    return f"{months} mo" if months >= 2 else f"{(on - born).days} d"


def summarise(
    *,
    kind: StatementKind,
    period: tuple[date, date],
    sections: list[Section],
    found: list[samples.StatementSample],
    info: dict[UUID, requests.BenchRequestInfo],
    people: dict[UUID, Any],
    raised: list[alerts.StatementAlert],
) -> dict[str, Any]:
    """Counts per section (and, detailed, one line per sample) as plain JSON: shown on
    screen and printed in the PDF from the same data."""
    per: dict[Section, dict[str, Any]] = {
        s: {
            "received": 0,
            "rejected": 0,
            "released": 0,
            "rejections": Counter(),
            "tests": Counter(),
            "turnaround": [],
            "criticals": Counter(),
            "criticals_acknowledged": 0,
        }
        for s in sections
    }
    for s in found:
        part = per[s.section]
        part["received"] += s.received_in_period
        if s.rejected_in_period:
            part["rejected"] += 1
            part["rejections"][REJECTION_WORDS.get(s.rejection_reason or "", "Not recorded")] += 1
        if s.released_at is not None:
            part["released"] += 1
            part["tests"].update(s.tests)
            if s.received_at is not None:
                part["turnaround"].append((s.released_at - s.received_at).total_seconds() / 3600)
    by_sample: dict[UUID, list[str]] = {}
    for a in raised:
        per[a.section]["criticals"][a.parameter] += 1
        per[a.section]["criticals_acknowledged"] += a.status == "acknowledged"
        by_sample.setdefault(a.sample_id, []).append(a.parameter)

    def section_out(section: Section) -> dict[str, Any]:
        part = per[section]
        tat = part["turnaround"]
        return {
            "section": section.value,
            "name": SECTION_WORDS[section],
            "received": part["received"],
            "rejected": part["rejected"],
            "released": part["released"],
            "rejections": [{"reason": r, "count": n} for r, n in part["rejections"].most_common()],
            "tests": [{"code": c, "count": n} for c, n in sorted(part["tests"].items())],
            "median_turnaround_hours": round(statistics.median(tat), 1) if tat else None,
            "criticals": [{"parameter": p, "count": n} for p, n in part["criticals"].most_common()],
            "criticals_acknowledged": part["criticals_acknowledged"],
        }

    request_ids = {s.request_id for s in found}
    patient_ids = {info[r].patient_id for r in request_ids if r in info}
    data: dict[str, Any] = {
        "kind": kind.value,
        "period_from": period[0].isoformat(),
        "period_to": period[1].isoformat(),
        "totals": {
            "patients": len(patient_ids),
            "requests": len(request_ids),
            "received": sum(p["received"] for p in per.values()),
            "rejected": sum(p["rejected"] for p in per.values()),
            "released": sum(p["released"] for p in per.values()),
            "tests_released": sum(sum(p["tests"].values()) for p in per.values()),
            "criticals": len(raised),
        },
        "sections": [section_out(s) for s in sections],
    }
    if kind is StatementKind.DETAILED:
        lines = []
        for s in sorted(
            found, key=lambda x: x.received_at or x.released_at or datetime.min.replace(tzinfo=UTC)
        ):
            request = info.get(s.request_id)
            person = people.get(request.patient_id) if request else None
            when = s.received_at or s.released_at
            if s.status is samples.SampleStatus.REJECTED:
                outcome = (
                    f"Rejected: {REJECTION_WORDS.get(s.rejection_reason or '', 'Not recorded')}"
                )
            elif s.status is samples.SampleStatus.RELEASED:
                outcome = "Released"
            else:
                outcome = "In progress"
            lines.append(
                {
                    "at": when.isoformat() if when else None,
                    "lab_no": request.lab_no if request else "",
                    "barcode": s.barcode,
                    "patient": f"{person.surname.upper()}, {person.other_names}" if person else "",
                    "sex": person.sex.value if person else "",
                    "age": _age(person.date_of_birth, (when or datetime.now(UTC)).date())
                    if person
                    else "",
                    "section": SECTION_WORDS[s.section],
                    "tests": s.tests,
                    "clinical_details": request.clinical_details if request else None,
                    "outcome": outcome,
                    "criticals": by_sample.get(s.id, []),
                }
            )
        data["lines"] = lines
    return data


@lru_cache
def _environment() -> Environment:
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["printable"] = pdf.printable
    return env


def render(
    data: dict[str, Any], *, lab_name: str, requester: str, made_at: datetime, zone: Any
) -> str:
    """The statement's PDF page: the same data, with a watermark on every page."""
    local = made_at.astimezone(zone)
    stamp = f"{local.day} {local:%b %Y, %H:%M}"
    lines = [
        line
        | {
            "at": (
                f"{(a := datetime.fromisoformat(line['at']).astimezone(zone)).day} {a:%b %H:%M}"
                if line["at"]
                else "—"
            )
        }
        for line in data.get("lines", [])
    ]
    return (
        _environment()
        .get_template("statement.html")
        .render(
            data=data,
            lines=lines,
            lab_name=lab_name,
            requester=requester,
            made_at=stamp,
            sections=", ".join(s["name"] for s in data["sections"]),
        )
    )
