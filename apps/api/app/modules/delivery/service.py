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
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import storage
from app.core.config import get_settings
from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.delivery import pdf, repository
from app.modules.delivery.models import ReportKind, ReportPdf
from app.modules.delivery.schemas import ReportOut, SampleReports
from app.modules.outbox import service as outbox
from app.modules.outbox.service import Event, EventError
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.results import service as results
from app.modules.samples import service as samples
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo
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
    sheet = await results.report_sheet(session, event.lab_id, sample_id)
    if sheet.status != "released":
        raise EventError("Sample is not released")

    sample = await samples.for_report(session, sample_id)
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
    html = pdf.render_html(context)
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
    kind = "image/svg+xml" if key.endswith(".svg") else "image/png"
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
        try:
            content = await storage.get(report.storage_key)
        except storage.StorageError as error:
            log.error("Report file missing from storage (report %s).", report.id)
            raise AppError(
                503,
                "report_unavailable",
                "This report can't be opened right now. Try again shortly.",
            ) from error
        if hashlib.sha256(content).hexdigest() != report.sha256:
            log.error("Report file failed its integrity check (report %s).", report.id)
            raise AppError(
                500, "report_integrity", "This report failed a safety check. Tell your Manager."
            )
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
