"""Delivery: result reports as stored PDFs (decision 041). Patient links (Stage 9) and
messages (Stage 10) join this module.

`make_report` is an outbox handler: the worker runs it after a release or an
amendment, inside the lab's transaction. It reads the results fresh, renders the PDF,
stores it, records it, and writes the audit entry, all in that one transaction. Run
twice for the same event, it does nothing the second time.
"""

import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import get_settings
from app.core.db import lab_transaction, transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims, create_result_grant, decode_result_grant
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.delivery import pdf, repository
from app.modules.delivery.models import LinkAudience, ReportKind, ReportPdf, ResultLink
from app.modules.delivery.schemas import (
    LinkLab,
    LinkOpened,
    LinkState,
    PatientLinkOut,
    PublicResult,
    PublicRow,
    PublicTest,
    ReportOut,
    SampleReports,
)
from app.modules.micro import service as micro
from app.modules.outbox import service as outbox
from app.modules.outbox.service import Event, EventError
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.results import service as results
from app.modules.samples import service as samples
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo
    from app.modules.micro.schemas import Isolate, MicroWork
    from app.modules.patients.schemas import PatientOut
    from app.modules.results.schemas import EntrySheet, SheetParameter

log = logging.getLogger(__name__)

_SEX = {"M": "Male", "F": "Female"}
_FLAG_SHOWN = {"H", "L", "CH", "CL", "ABN"}
_CRITICAL = {"CH", "CL"}
_EN_DASH = chr(0x2013)  # between range limits, e.g. "3.5 to 5.1" printed with a dash


# ── Making the report (outbox handler) ───────────────────────────────────
async def make_report(session: AsyncSession, event: Event) -> None:
    if await repository.made_for_event(session, event.id):
        return  # this event's report already exists: a repeated job does nothing
    sample_id = UUID(event.payload["sample_id"])
    sample = await samples.for_report(session, sample_id)
    if sample.section is Section.MICROBIOLOGY:
        await _make_micro_report(session, event, sample)
        return
    sheet = await results.report_sheet(session, event.lab_id, sample_id)
    if sheet.status != "released":
        raise EventError("Sample is not released")

    request = await requests.for_report(session, sample.request_id)
    patient = await patients.patient_for_label(session, request.patient_id)
    lab = await tenants.letterhead(session, event.lab_id)

    version = await repository.latest_version(session, sample_id) + 1
    kind = ReportKind.AMENDED if sheet.amended else ReportKind.FINAL
    context = report_context(
        sheet=sheet,
        lab=lab,
        logo=await _logo(lab.logo_key),
        request=request,
        hospital_no=patient.hospital_no,
        specimen=sample.specimen_name,
        collected_at=sample.collected_at,
        kind=kind,
        version=version,
        now=datetime.now(UTC),
        platform_name=get_settings().platform_name,
    )
    await _publish(session, event, sample_id, version, kind, pdf.render_html(context))


async def _make_micro_report(
    session: AsyncSession, event: Event, sample: samples.EntrySample
) -> None:
    """A microbiology PDF (decision 059): preliminary while the culture grows, then the
    final report, then amended ones. A preliminary job that runs after the final
    release makes nothing: the final report already replaces it."""
    data = await micro.report_data(session, sample.id)
    released = data.sample.status is samples.SampleStatus.RELEASED
    if event.event_type == "micro.preliminary":
        if released:
            return
        kind = ReportKind.PRELIMINARY
    else:
        if not released:
            raise EventError("Sample is not released")
        kind = ReportKind.AMENDED if data.amended else ReportKind.FINAL
    request = await requests.for_report(session, sample.request_id)
    patient = await patients.patient_for_label(session, request.patient_id)
    lab = await tenants.letterhead(session, event.lab_id)
    version = await repository.latest_version(session, sample.id) + 1
    context = micro_report_context(
        data=data,
        lab=lab,
        logo=await _logo(lab.logo_key),
        request=request,
        patient=patient,
        kind=kind,
        version=version,
        now=datetime.now(UTC),
        platform_name=get_settings().platform_name,
    )
    await _publish(
        session, event, sample.id, version, kind, pdf.render_html(context, "micro_report.html")
    )


async def _publish(
    session: AsyncSession,
    event: Event,
    sample_id: UUID,
    version: int,
    kind: ReportKind,
    html: str,
) -> None:
    """HTML to PDF, stored with its fingerprint, recorded, audited."""
    try:
        document = await asyncio.to_thread(pdf.html_to_pdf, html)
    except pdf.PdfEngineMissing as error:
        raise EventError(str(error)) from error

    digest = hashlib.sha256(document).hexdigest()
    key = f"labs/{event.lab_id}/reports/{sample_id}/v{version}-{event.id}.pdf"
    try:
        await storage.put(key, document, "application/pdf")
    except storage.StorageError as error:
        raise EventError(str(error)) from error

    report = ReportPdf(
        id=uuid7(),
        lab_id=event.lab_id,
        sample_id=sample_id,
        version=version,
        kind=kind,
        storage_key=key,
        sha256=digest,
        size_bytes=len(document),
        source_event_id=event.id,
    )
    await repository.add(session, report)
    await audit.record(
        session,
        lab_id=event.lab_id,
        actor_type=ActorType.SYSTEM,
        actor_id=None,
        action="report.generated",
        entity="sample",
        entity_id=sample_id,
        after={
            "report_id": str(report.id),
            "version": version,
            "kind": kind.value,
            "sha256": digest,
        },
    )


async def _logo(key: str | None) -> str | None:
    """The lab's logo as a data URI, so the PDF needs nothing from the network."""
    if not key:
        return None
    try:
        data = await storage.get(key)
    except storage.StorageError:
        log.warning("Lab logo missing from storage; report made without it.")
        return None
    kind = "image/jpeg" if key.endswith(".jpg") else "image/png"  # only PNG/JPEG are accepted
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


# ── What the template shows (pure: tested without the PDF engine) ────────
def report_context(
    *,
    sheet: "EntrySheet",
    lab: tenants.Letterhead,
    logo: str | None,
    request: requests.ReportRequest,
    hospital_no: str | None,
    specimen: str,
    collected_at: datetime | None,
    kind: ReportKind,
    version: int,
    now: datetime,
    platform_name: str,
) -> dict[str, Any]:
    zone = lab.timezone
    p = pdf.printable
    tests = []
    any_no_range = False
    reasons: list[str] = []
    for test in sheet.tests:
        rows = []
        for param in test.parameters:
            row = _row(param)
            any_no_range = any_no_range or row["range"] == "No range for this age"
            reason = param.current.amend_reason if param.current else None
            if reason and reason not in reasons:
                reasons.append(reason)
            rows.append({k: p(v) if isinstance(v, str) else v for k, v in row.items()})
        tests.append({"name": p(test.name), "rows": rows})

    contact = [x for x in (lab.legal_name, lab.address, lab.phone, lab.email) if x]
    doctor = request.doctor_name
    if doctor and request.doctor_facility:
        doctor = f"{doctor}, {request.doctor_facility}"
    patient = sheet.patient
    return {
        "lab": {"name": lab.name, "contact": contact, "logo": logo},
        "signatories": [{"name": name, "title": title} for name, title in lab.signatories],
        "section_name": samples.SECTION_NAMES[Section(sheet.section)],
        "kind": kind.value,
        "kind_label": "Amended report" if kind is ReportKind.AMENDED else "Final report",
        "first_released": _when(sheet.released_at, zone),
        "patient": {
            "name": patient.name,
            "sex": _SEX.get(patient.sex, patient.sex),
            "age": _age(patient.age_days, patient.age_years),
            "dob": _day(patient.date_of_birth) + (" (estimated)" if patient.dob_estimated else ""),
            "hospital_no": hospital_no,
        },
        "request": {
            "lab_no": request.lab_no,
            "doctor": doctor,
            "clinical_details": request.clinical_details,
        },
        "sample": {
            "barcode": sheet.barcode,
            "specimen": specimen,
            "collected": _when(collected_at, zone),
            "received": _when(sheet.received_at, zone),
            "released": _when(sheet.released_at, zone),
            "priority": "STAT" if sheet.is_stat else "Routine",
        },
        "tests": tests,
        "reasons": reasons,
        "any_no_range": any_no_range,
        "entered_by": ", ".join(sheet.entered_by),
        "verified_by": sheet.verified_by,
        "amended_by": sheet.amended_by,
        "amended_at": _when(sheet.amended_at, zone),
        "released_at": _when(sheet.released_at, zone),
        "version": version,
        "generated_at": _when(now, zone),
        "platform_name": platform_name,
    }


def _row(param: "SheetParameter") -> dict[str, Any]:
    current = param.current
    flag = current.flag if current and current.flag in _FLAG_SHOWN else ""
    if current is None:
        value, was = "—", (f"Not calculated: {param.calc_note}" if param.calc_note else None)
    else:
        value, was = current.value, current.was
    return {
        "name": param.name,
        "calculated": bool(param.formula),
        "value": value,
        "was": was,
        "flag": flag,
        "critical": flag in _CRITICAL,
        "unit": param.unit or "",
        "range": _range(param),
    }


def _range(param: "SheetParameter") -> str:
    if param.range_note:
        return param.range_note
    shown = param.range
    if shown is None or (shown.low is None and shown.high is None):
        return ""
    if shown.low is not None and shown.high is not None:
        return f"{_num(shown.low)} {_EN_DASH} {_num(shown.high)}"
    if shown.low is not None:
        return f"≥ {_num(shown.low)}"
    return f"≤ {_num(shown.high)}"


def _num(value: float | None) -> str:
    return format(Decimal(str(value)).normalize(), "f")


def _when(moment: datetime | None, zone: ZoneInfo) -> str:
    if moment is None:
        return "—"
    local = moment.astimezone(zone)
    return f"{local.day} {local:%b %Y, %H:%M}"


def _day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _age(days: int, years: int) -> str:
    if years >= 2:
        return f"{years} years"
    if days >= 61:
        return f"{days // 30} months"
    return f"{days} days"


# ── Microbiology on paper (decision 059; pure: tested without the PDF engine) ─
_MICROSCOPY = (
    ("pus_cells", "Pus cells"),
    ("red_cells", "Red cells"),
    ("epithelial_cells", "Epithelial cells"),
    ("yeast_cells", "Yeast cells"),
    ("casts", "Casts"),
    ("crystals", "Crystals"),
    ("parasites", "Parasites"),
    ("other", "Other"),
)
_ARRANGEMENT = {"clusters": " in clusters", "chains": " in chains", "pairs": " in pairs"}


def gram_line(reaction: str, shape: str, arrangement: str | None, amount: str) -> str:
    """e.g. "Many Gram-negative bacilli", "Few Gram-positive cocci in clusters"."""
    sign = "positive" if reaction == "pos" else "negative"
    return f"{amount.capitalize()} Gram-{sign} {shape}{_ARRANGEMENT.get(arrangement or '', '')}"


def culture_line(result: str, hours: int | None) -> str:
    after = f" after {hours} hours of incubation" if hours else ""
    return {
        "pending": "Culture in progress",
        "no_growth": f"No growth{after}",
        "growth": f"Growth{after}",
        "mixed_growth": f"Mixed growth{after}",
        "contaminated": "Contaminated: please send a fresh specimen",
    }[result]


def _isolate(isolate: "Isolate") -> dict[str, Any]:
    p = pdf.printable
    detail = [f"{isolate.growth.capitalize()} growth"]
    if isolate.colony_count:
        detail.append(p(isolate.colony_count))
    return {
        "organism": p(isolate.organism),
        "detail": ", ".join(detail),
        "lines": [
            {
                "antibiotic": p(s.antibiotic),
                "result": s.result or "",
                "resistant": s.result == "R",
                "zone": "" if s.zone_mm is None else str(s.zone_mm),
                "mic": p(s.mic or ""),
            }
            for s in isolate.susceptibilities
        ],
    }


def _micro_test(name: str, work: "MicroWork", reasons: list[str]) -> dict[str, Any]:
    p = pdf.printable
    macro = ", ".join(p(x) for x in (work.macroscopy.appearance, work.macroscopy.note) if x)
    microscopy = [
        {"name": label, "value": p(value)}
        for key, label in _MICROSCOPY
        if (value := getattr(work.microscopy, key))
    ]
    return {
        "name": p(name),
        "macroscopy": macro,
        "microscopy": microscopy,
        "gram": [gram_line(g.reaction, g.shape, g.arrangement, g.amount) for g in work.gram_stain],
        "culture": culture_line(work.culture.result, work.culture.incubated_hours),
        "culture_note": p(work.culture.note or ""),
        "isolates": [_isolate(i) for i in work.isolates],
        "any_mic": any(s.mic for i in work.isolates for s in i.susceptibilities),
        "comment": p(work.comment or ""),
        "reasons": [p(r) for r in reasons],
    }


def micro_report_context(
    *,
    data: "micro.MicroReportData",
    lab: tenants.Letterhead,
    logo: str | None,
    request: requests.ReportRequest,
    patient: "PatientOut",
    kind: ReportKind,
    version: int,
    now: datetime,
    platform_name: str,
) -> dict[str, Any]:
    zone = lab.timezone
    sample = data.sample
    at = (sample.collected_at or now).astimezone(zone).date()
    days = (at - patient.date_of_birth).days
    years = (
        at.year
        - patient.date_of_birth.year
        - ((at.month, at.day) < (patient.date_of_birth.month, patient.date_of_birth.day))
    )
    contact = [x for x in (lab.legal_name, lab.address, lab.phone, lab.email) if x]
    doctor = request.doctor_name
    if doctor and request.doctor_facility:
        doctor = f"{doctor}, {request.doctor_facility}"
    labels = {
        ReportKind.PRELIMINARY: "Preliminary report",
        ReportKind.FINAL: "Final report",
        ReportKind.AMENDED: "Amended report",
    }
    return {
        "lab": {"name": lab.name, "contact": contact, "logo": logo},
        "signatories": [{"name": name, "title": title} for name, title in lab.signatories],
        "section_name": samples.SECTION_NAMES[Section.MICROBIOLOGY],
        "kind": kind.value,
        "kind_label": labels[kind],
        "first_released": _when(data.released_at, zone),
        "patient": {
            "name": f"{patient.surname.upper()}, {patient.other_names}",
            "sex": _SEX.get(patient.sex.value, patient.sex.value),
            "age": _age(days, years),
            "dob": _day(patient.date_of_birth) + (" (estimated)" if patient.dob_estimated else ""),
            "hospital_no": patient.hospital_no,
        },
        "request": {
            "lab_no": request.lab_no,
            "doctor": doctor,
            "clinical_details": request.clinical_details,
        },
        "sample": {
            "barcode": sample.barcode,
            "specimen": sample.specimen_name,
            "collected": _when(sample.collected_at, zone),
            "received": _when(sample.received_at, zone),
            "released": _when(data.released_at, zone),
            "priority": "STAT" if sample.is_stat else "Routine",
        },
        "tests": [_micro_test(t.name, t.work, t.reasons) for t in data.tests],
        "entered_by": ", ".join(data.entered_by),
        "preliminary_by": data.preliminary_by,
        "preliminary_at": _when(data.preliminary_at, zone),
        "verified_by": data.verified_by,
        "released_at": _when(data.released_at, zone),
        "amended_by": data.amended_by,
        "amended_at": _when(data.amended_at, zone),
        "version": version,
        "generated_at": _when(now, zone),
        "platform_name": platform_name,
    }


# ── Staff open reports (PAGES 23, review) ────────────────────────────────
def _report_not_found() -> AppError:
    return AppError(404, "report_not_found", "We couldn't find that report.")


def _may_view(claims: AccessClaims, sample: samples.EntrySample) -> None:
    """ROLES.md: the Manager sees every report; scientists their sections' reports;
    Front Desk prints released reports for patients who collect them in person
    (decision 042), any section, but never results still on the bench."""
    if "manager" in claims.roles:
        return
    bench = {"lab_scientist", "chief_scientist"} & set(claims.roles)
    if bench and sample.section.value in claims.sections:
        return
    if "front_desk" in claims.roles and sample.status is samples.SampleStatus.RELEASED:
        return
    raise AppError(403, "forbidden", "This report isn't available to your role.")


async def reports_for_sample(claims: AccessClaims, sample_id: UUID) -> SampleReports:
    async with lab_transaction(claims.lab_id) as session:
        sample = await samples.for_report(session, sample_id)
        _may_view(claims, sample)
        rows = await repository.for_sample(session, sample_id)
        waiting, failed = await outbox.sample_jobs(session, sample_id)
        return SampleReports(
            items=[
                ReportOut(
                    id=r.id, version=r.version, kind=r.kind.value, generated_at=r.generated_at
                )
                for r in reversed(rows)  # newest first
            ],
            pending=waiting,  # released or amended; the worker hasn't made it yet
            failed=failed and not waiting,
        )


@dataclass(frozen=True)
class ReportFile:
    content: bytes
    filename: str


async def open_report(claims: AccessClaims, report_id: UUID, client: "ClientInfo") -> ReportFile:
    """The stored PDF, checked against its fingerprint, with the opening audited."""
    async with lab_transaction(claims.lab_id) as session:
        report = await repository.get(session, report_id)
        if report is None:
            raise _report_not_found()
        sample = await samples.for_report(session, report.sample_id)
        _may_view(claims, sample)
        content = await _stored_file(report)
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="report.opened",
            entity="sample",
            entity_id=report.sample_id,
            after={"report_id": str(report.id), "version": report.version},
            ip=client.ip,
        )
        request = await requests.for_report(session, sample.request_id)
    return ReportFile(content=content, filename=f"report-{request.lab_no}-v{report.version}.pdf")


async def _stored_file(report: ReportPdf) -> bytes:
    """The report's bytes, refused if the file changed since it was made (SHA-256)."""
    try:
        content = await storage.get(report.storage_key)
    except storage.StorageError as error:
        log.error("Report file missing from storage (report %s).", report.id)
        raise AppError(
            503, "report_unavailable", "This report can't be opened right now. Try again shortly."
        ) from error
    if hashlib.sha256(content).hexdigest() != report.sha256:
        log.error("Report file failed its integrity check (report %s).", report.id)
        raise AppError(
            500, "report_integrity", "This report failed a safety check. Tell your Manager."
        )
    return content


# ── Patient result links (FLOWS §7, decision 043) ────────────────────────
LOCK_AFTER: Final = 5  # wrong tries in a row before a pause
LOCK_MINUTES: Final = 30
BLOCK_AFTER: Final = 10  # wrong tries in all: the link stops; the lab sends a new one


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _link_lab(lab: tenants.Letterhead) -> LinkLab:
    return LinkLab(name=lab.name, phone=lab.phone)


async def create_patient_link(
    claims: AccessClaims, sample_id: UUID, client: "ClientInfo"
) -> PatientLinkOut:
    """Front Desk or the Manager makes the link for a released sample and gives it to
    the patient (by WhatsApp from Stage 10; until then they copy it). A new link
    replaces the old one. The token is never stored, so the response isn't kept for
    idempotent replay either: making it twice just makes a newer link."""
    if not {"front_desk", "manager"} & set(claims.roles):
        raise AppError(403, "forbidden", "Front Desk or the Manager sends result links.")
    now = datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    async with lab_transaction(claims.lab_id) as session:
        sample = await samples.for_report(session, sample_id)
        if sample.status is not samples.SampleStatus.RELEASED:
            raise AppError(409, "not_released", "Results go to the patient once released.")
        request = await requests.for_report(session, sample.request_id)
        patient = await patients.patient_for_label(session, request.patient_id)
        if not patient.phone or len(patient.phone) < 4:
            raise AppError(
                422,
                "no_phone",
                "Add the patient's phone number first: the link asks for its last 4 digits.",
            )
        lab = await tenants.letterhead(session, claims.lab_id)
        replaced = await repository.revoke_live(session, sample_id, LinkAudience.PATIENT, now)
        row = ResultLink(
            id=uuid7(),
            lab_id=claims.lab_id,
            sample_id=sample_id,
            audience=LinkAudience.PATIENT,
            token_hash=_token_hash(token),
            expires_at=now + timedelta(hours=lab.link_expiry_hours),
            created_by=claims.user_id,
            created_at=now,
        )
        await repository.add_link(session, row)
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="result_link.created",
            entity="sample",
            entity_id=sample_id,
            after={
                "link_id": str(row.id),
                "expires_at": row.expires_at.isoformat(),
                "replaced": replaced,
            },
            ip=client.ip,
        )
    # The token rides in the fragment (after #): browsers never send it to any server,
    # so it stays out of access logs and link previews (decision 043).
    url = f"{get_settings().public_web_url}/r#{token}"
    return PatientLinkOut(
        url=url,
        expires_at=row.expires_at,
        phone=patient.phone,
        message=link_message(
            first_name=patient.other_names.split()[0] if patient.other_names else "",
            lab_name=lab.name,
            url=url,
            expires_at=row.expires_at,
            zone=lab.timezone,
        ),
    )


def link_message(
    *, first_name: str, lab_name: str, url: str, expires_at: datetime, zone: ZoneInfo
) -> str:
    """What Front Desk sends from the lab's own WhatsApp (decision 061). No result in it:
    only the link, which asks for the last 4 digits of the patient's phone."""
    until = expires_at.astimezone(zone)
    hello = f"Hello {first_name}," if first_name else "Hello,"
    return (
        f"{hello} your results from {lab_name} are ready. Open this link and enter the last "
        f"4 digits of your phone number to see them: {url} "
        f"The link works until {until.day} {until:%b %Y, %H:%M}."
    )


def _link_not_found() -> AppError:
    return AppError(
        404, "link_not_found", "This link isn't valid. Check you opened the whole link."
    )


LinkStateName = Literal["ready", "expired", "replaced", "locked", "blocked", "unavailable"]


def _state(link: ResultLink, lab: tenants.Letterhead, now: datetime) -> LinkStateName:
    if not lab.active:
        return "unavailable"
    if link.revoked_at is not None:
        return "blocked" if link.failed_attempts >= BLOCK_AFTER else "replaced"
    if link.expires_at <= now:
        return "expired"
    if link.locked_until is not None and link.locked_until > now:
        return "locked"
    return "ready"


async def check_link(token: str) -> LinkState:
    """Before the phone digits: is this link usable, and whose lab is it?"""
    token_hash = _token_hash(token)
    async with transaction() as session:
        lab_id = await repository.lab_for_token(session, token_hash)
    if lab_id is None:
        raise _link_not_found()
    async with lab_transaction(lab_id) as session:
        link = await repository.link_by_hash(session, token_hash)
        if link is None:
            raise _link_not_found()
        lab = await tenants.letterhead(session, lab_id)
        state = _state(link, lab, datetime.now(UTC))
        return LinkState(
            lab=_link_lab(lab),
            state=state,
            locked_until=link.locked_until if state == "locked" else None,
        )


_REFUSALS: Final = {
    "unavailable": (403, "lab_unavailable", "Results from this lab aren't available right now."),
    "replaced": (
        410,
        "link_replaced",
        "This link was replaced by a newer one. Use the latest message from the lab.",
    ),
    "blocked": (
        410,
        "link_blocked",
        "This link was stopped after too many wrong tries. Ask the lab for a new one.",
    ),
    "expired": (410, "link_expired", "This link has expired. Ask the lab for a new one."),
}


async def open_link(token: str, digits: str, client: "ClientInfo") -> LinkOpened:
    """The patient proves the link is theirs with the last 4 digits of their phone.
    5 wrong tries in a row pause the link for 30 minutes; 10 in all stop it for good.
    Every try is recorded, right or wrong."""
    token_hash = _token_hash(token)
    async with transaction() as session:
        lab_id = await repository.lab_for_token(session, token_hash)
    if lab_id is None:
        raise _link_not_found()

    refusal: AppError | None = None
    opened: LinkOpened | None = None
    async with lab_transaction(lab_id) as session:
        link = await repository.link_by_hash(session, token_hash)
        if link is None:
            raise _link_not_found()
        lab = await tenants.letterhead(session, lab_id)
        now = datetime.now(UTC)
        state = _state(link, lab, now)
        if state == "locked" and link.locked_until is not None:
            raise AppError(
                423,
                "link_locked",
                f"Too many wrong tries. Try again after {_clock(link.locked_until, lab.timezone)}.",
            )
        if state in _REFUSALS:
            raise AppError(*_REFUSALS[state])

        sample = await samples.for_report(session, link.sample_id)
        request = await requests.for_report(session, sample.request_id)
        patient = await patients.patient_for_label(session, request.patient_id)
        phone = patient.phone or ""
        if len(phone) < 4 or not hmac.compare_digest(phone[-4:], digits):
            # Recorded and committed, then refused (raising inside would roll it back).
            refusal = await _wrong_digits(session, link, lab, now, client)
        else:
            link.failed_attempts = 0
            link.locked_until = None
            link.first_opened_at = link.first_opened_at or now
            link.last_opened_at = now
            await audit.record(
                session,
                lab_id=lab_id,
                actor_type=ActorType.PATIENT_LINK,
                actor_id=link.id,
                action="result_link.opened",
                entity="sample",
                entity_id=link.sample_id,
                ip=client.ip,
            )
            sheet = await results.report_sheet(session, lab_id, link.sample_id)
            opened = LinkOpened(
                grant=create_result_grant(link.id, lab_id),
                result=_public_result(
                    sheet,
                    lab,
                    collected_at=sample.collected_at,
                    report_ready=await repository.newest(session, link.sample_id) is not None,
                ),
            )
    if refusal is not None or opened is None:
        raise refusal or _link_not_found()
    return opened


async def _wrong_digits(
    session: AsyncSession,
    link: ResultLink,
    lab: tenants.Letterhead,
    now: datetime,
    client: "ClientInfo",
) -> AppError:
    link.failed_attempts += 1
    action = "result_link.wrong_digits"
    if link.failed_attempts >= BLOCK_AFTER:
        link.revoked_at = now
        action = "result_link.blocked"
        error = AppError(*_REFUSALS["blocked"])
    elif link.failed_attempts % LOCK_AFTER == 0:
        until = now + timedelta(minutes=LOCK_MINUTES)
        link.locked_until = until
        action = "result_link.locked"
        error = AppError(
            423,
            "link_locked",
            f"Too many wrong tries. Try again after {_clock(until, lab.timezone)}.",
        )
    else:
        left = LOCK_AFTER - link.failed_attempts % LOCK_AFTER
        error = AppError(
            401,
            "wrong_digits",
            f"Those digits don't match. {left} {'try' if left == 1 else 'tries'} left "
            "before a 30-minute pause.",
            "digits",
        )
    await audit.record(
        session,
        lab_id=link.lab_id,
        actor_type=ActorType.PATIENT_LINK,
        actor_id=link.id,
        action=action,
        entity="sample",
        entity_id=link.sample_id,
        after={"failed_attempts": link.failed_attempts},
        ip=client.ip,
    )
    return error


def _clock(moment: datetime, zone: ZoneInfo) -> str:
    return moment.astimezone(zone).strftime("%H:%M")


def _public_result(
    sheet: "EntrySheet",
    lab: tenants.Letterhead,
    *,
    collected_at: datetime | None,
    report_ready: bool,
) -> PublicResult:
    reasons: list[str] = []
    tests = []
    for test in sheet.tests:
        rows = []
        for param in test.parameters:
            row = _row(param)
            reason = param.current.amend_reason if param.current else None
            if reason and reason not in reasons:
                reasons.append(reason)
            rows.append(
                PublicRow(
                    name=row["name"],
                    value=row["value"],
                    flag=row["flag"],
                    unit=row["unit"],
                    range=row["range"],
                    calculated=row["calculated"],
                    was=row["was"],
                )
            )
        tests.append(PublicTest(name=test.name, rows=rows))
    patient = sheet.patient
    return PublicResult(
        lab=_link_lab(lab),
        lab_address=lab.address,
        section=samples.SECTION_NAMES[Section(sheet.section)],
        patient_name=patient.name,
        sex=_SEX.get(patient.sex, patient.sex),
        age=_age(patient.age_days, patient.age_years),
        barcode=sheet.barcode,
        collected_at=collected_at,
        released_at=sheet.released_at,
        amended=sheet.amended,
        reasons=reasons,
        tests=tests,
        report_ready=report_ready,
    )


async def patient_pdf(grant_token: str, client: "ClientInfo") -> ReportFile:
    """The newest PDF for the link's sample, while the 15-minute grant lasts and the
    link itself is still good."""
    grant = decode_result_grant(grant_token)
    if grant is None:
        raise AppError(401, "grant_expired", "Your access ran out. Enter the 4 digits again.")
    async with lab_transaction(grant.lab_id) as session:
        link = await repository.link(session, grant.link_id)
        if link is None:
            raise _link_not_found()
        lab = await tenants.letterhead(session, grant.lab_id)
        state = _state(link, lab, datetime.now(UTC))
        if state in _REFUSALS:
            raise AppError(*_REFUSALS[state])
        report = await repository.newest(session, link.sample_id)
        if report is None:
            raise AppError(
                409, "report_not_ready", "The PDF is still being prepared. Try again in a minute."
            )
        content = await _stored_file(report)
        await audit.record(
            session,
            lab_id=grant.lab_id,
            actor_type=ActorType.PATIENT_LINK,
            actor_id=link.id,
            action="report.opened",
            entity="sample",
            entity_id=link.sample_id,
            after={"report_id": str(report.id), "version": report.version},
            ip=client.ip,
        )
        sample = await samples.for_report(session, link.sample_id)
        request = await requests.for_report(session, sample.request_id)
    return ReportFile(content=content, filename=f"result-{request.lab_no}.pdf")


async def live_patient_links(session: AsyncSession, sample_ids: list[UUID]) -> dict[UUID, datetime]:
    """When each sample's working patient link was made (Front Desk's Home, decision 053)."""
    return await repository.live_patient_links(session, sample_ids, datetime.now(UTC))
