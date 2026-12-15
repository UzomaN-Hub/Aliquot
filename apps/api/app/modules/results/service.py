"""Result entry for chemical pathology (PAGES 21, FLOWS §4.3, decision 037).

A scientist of the sample's section types values; the server is the authority on
everything that follows: rounding, the range that applies to this patient, the flag,
and the calculated values. Each save adds a VERSION; nothing stored is ever edited.
Once every value of every test is in, the sample moves on to verification (Stage 8).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.alerts import service as alerts
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.catalogue import service as catalogue
from app.modules.catalogue.service import EntryParameter, EntryTest
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.outbox import service as outbox
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.results import clinical, repository
from app.modules.results.models import Result, ResultFlag, TestRun, TestRunStatus
from app.modules.results.schemas import (
    AmendRequest,
    CurrentValue,
    EntrySheet,
    PreviousValue,
    RangeShown,
    SaveResultsRequest,
    SendBackRequest,
    SheetParameter,
    SheetPatient,
    SheetTest,
)
from app.modules.samples import service as samples
from app.modules.samples.service import SampleStatus
from app.modules.staff import service as staff
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

# Values may be entered on a sample that's received, part-way, or resulted but not yet
# verified (a correction makes a new version). Verification (Stage 8) closes the door.
ENTRY_STATUSES = frozenset({SampleStatus.RECEIVED, SampleStatus.IN_PROGRESS, SampleStatus.RESULTED})
LARGEST = Decimal("1e9")


def _why_closed(status: SampleStatus) -> str:
    if status in (SampleStatus.AWAITING_COLLECTION, SampleStatus.COLLECTED):
        return "Receive this sample at reception before entering results."
    if status is SampleStatus.REJECTED:
        return "This sample was rejected. Enter results on its recollection."
    return "This sample's results are verified. Changes go through an amendment."


@dataclass(frozen=True)
class _Patient:
    name: str
    sex: str
    date_of_birth: date
    dob_estimated: bool
    age_days: int
    age_years: int


async def _patient(
    session: AsyncSession, lab_id: UUID, patient_id: UUID, taken: datetime | None
) -> _Patient:
    """The patient's age on the day the sample was taken, in the lab's timezone: that
    is the age the reference range is chosen by."""
    person = await patients.patient_for_label(session, patient_id)
    zone = await tenants.lab_timezone(session, lab_id)
    on = (taken or datetime.now(UTC)).astimezone(zone).date()
    dob = person.date_of_birth
    years = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
    return _Patient(
        name=f"{person.surname.upper()}, {person.other_names}",
        sex=person.sex.value,
        date_of_birth=dob,
        dob_estimated=person.dob_estimated,
        age_days=(on - dob).days,
        age_years=years,
    )


def _ranges(param: EntryParameter) -> list[clinical.Range]:
    return [
        clinical.Range(
            sex=r.sex,
            age_min_days=r.age_min_days,
            age_max_days=r.age_max_days,
            low=r.low,
            high=r.high,
            critical_low=r.critical_low,
            critical_high=r.critical_high,
        )
        for r in param.ranges
    ]


def _shown(value: Decimal | None, decimals: int) -> str:
    return "" if value is None else str(clinical.rounded(value, decimals))


def _value_out(row: Result, param: EntryParameter, replaced: Result | None = None) -> CurrentValue:
    text = (
        _shown(row.value_numeric, param.decimals)
        if row.value_numeric is not None
        else (row.value_text or "")
    )
    return CurrentValue(
        value=text,
        flag=row.flag.value if row.flag else None,
        version=row.version,
        entered_at=row.entered_at,
        amend_reason=row.amend_reason,
        was=_value_out(replaced, param).value if replaced is not None else None,
    )


def _numeric_inputs(current: dict[UUID, Result], test: EntryTest) -> dict[str, Decimal]:
    return {
        p.code: current[p.id].value_numeric  # type: ignore[misc]
        for p in test.parameters
        if p.id in current and current[p.id].value_numeric is not None and not p.formula
    }


async def _load(
    session: AsyncSession,
    claims: AccessClaims | None,
    sample_id: UUID,
    *,
    lock: bool,
    lab_id: UUID | None = None,
) -> tuple[Any, Any, _Patient, list[EntryTest], dict[UUID, TestRun], dict[UUID, Result]]:
    """Everything about a sample's results. `claims` is the person asking (their
    section is checked); None is the worker making the report for `lab_id`, inside
    that lab's RLS."""
    if claims is None:
        if lab_id is None:
            raise ValueError("A report needs the lab it belongs to")
        sample = await samples.for_report(session, sample_id)
    else:
        lab_id = claims.lab_id
        sample = await samples.for_entry(session, claims, sample_id, lock=lock)
        if sample.section is Section.MICROBIOLOGY:
            # Staged work over days, not a grid of values (decision 056).
            raise AppError(
                409,
                "micro_workbench",
                "Microbiology work is recorded on the microbiology workbench.",
            )
    request = await requests.for_bench(session, sample.request_id)
    patient = await _patient(session, lab_id, request.patient_id, sample.collected_at)
    tests = await catalogue.entry_definitions(session, sample.test_ids)
    runs = {r.test_id: r for r in await repository.runs_for_sample(session, sample.id, lock=lock)}
    current = {
        r.parameter_id: r
        for r in await repository.current_results(session, [r.id for r in runs.values()])
    }
    return sample, request, patient, tests, runs, current


@dataclass(frozen=True)
class _Extras:
    previous: dict[UUID, tuple[Result, TestRun]]
    names: dict[UUID, str]
    sent_back: str | None
    replaced: dict[UUID, Result]


async def _extras(
    session: AsyncSession,
    sample: Any,
    request: Any,
    tests: list[EntryTest],
    runs: dict[UUID, TestRun],
    current: dict[UUID, Result],
) -> _Extras:
    """What the review adds: earlier released values, and who did what."""
    # `requests` is our lab-requests module, not the HTTP library: no web call here.
    # nosemgrep
    request_ids = await requests.request_ids_for_patient(session, request.patient_id)
    earlier = [
        sid
        for sid in await samples.released_samples_for(session, request_ids, sample.section)
        if sid != sample.id
    ]
    parameter_ids = [p.id for t in tests for p in t.parameters]
    people = (
        [r.entered_by for r in runs.values() if r.entered_by]
        + [r.verified_by for r in runs.values() if r.verified_by]
        + [r.entered_by for r in current.values() if r.amend_reason]
    )
    return _Extras(
        previous=await repository.previous(session, earlier, parameter_ids),
        names=await staff.names(session, people),
        sent_back=await samples.return_note(session, sample.id),
        replaced=await repository.replaced_values(session, list(current.values())),
    )


async def sheet(claims: AccessClaims, sample_id: UUID) -> EntrySheet:
    async with lab_transaction(claims.lab_id) as session:
        return await _full_sheet(session, claims, sample_id)


async def _full_sheet(
    session: AsyncSession,
    claims: AccessClaims | None,
    sample_id: UUID,
    lab_id: UUID | None = None,
) -> EntrySheet:
    sample, request, patient, tests, runs, current = await _load(
        session, claims, sample_id, lock=False, lab_id=lab_id
    )
    extras = await _extras(session, sample, request, tests, runs, current)
    roles = claims.roles if claims else ()
    return _sheet(roles, sample, request, patient, tests, runs, current, extras)


async def report_sheet(session: AsyncSession, lab_id: UUID, sample_id: UUID) -> EntrySheet:
    """The released results as the report shows them, for the worker (decision 041).
    Runs inside the caller's lab transaction; no person, so nothing is editable."""
    return await _full_sheet(session, None, sample_id, lab_id)


def _sheet(
    roles: tuple[str, ...],
    sample: Any,
    request: Any,
    patient: _Patient,
    tests: list[EntryTest],
    runs: dict[UUID, TestRun],
    current: dict[UUID, Result],
    extras: _Extras,
) -> EntrySheet:
    amendments = [r for r in current.values() if r.amend_reason]
    latest = max(amendments, key=lambda r: r.entered_at) if amendments else None
    out: list[SheetTest] = []
    for test in tests:
        inputs = _numeric_inputs(current, test)
        params: list[SheetParameter] = []
        for p in test.parameters:
            applies = clinical.pick_range(_ranges(p), patient.sex, patient.age_days)
            calc_note = None
            if p.formula and p.id not in current:
                calc_note = clinical.calculate(
                    p.formula, inputs, patient.sex, patient.age_years
                ).note
            params.append(
                SheetParameter(
                    id=p.id,
                    code=p.code,
                    name=p.name,
                    unit=p.unit,
                    decimals=p.decimals,
                    value_type=p.value_type,
                    choices=p.choices,
                    formula=p.formula,
                    range=RangeShown(
                        low=_float(applies.low),
                        high=_float(applies.high),
                        critical_low=_float(applies.critical_low),
                        critical_high=_float(applies.critical_high),
                    )
                    if applies
                    else None,
                    range_note=(
                        clinical.NO_RANGE_NOTE
                        if applies is None and p.value_type == "numeric"
                        else None
                    ),
                    current=(
                        _value_out(current[p.id], p, extras.replaced.get(p.id))
                        if p.id in current
                        else None
                    ),
                    calc_note=calc_note,
                    previous=_previous(extras.previous.get(p.id), p),
                )
            )
        run = runs.get(test.id)
        out.append(
            SheetTest(
                id=test.id,
                code=test.code,
                name=test.name,
                status=run.status.value if run else TestRunStatus.PENDING.value,
                parameters=params,
            )
        )
    return EntrySheet(
        sample_id=sample.id,
        barcode=sample.barcode,
        section=sample.section,
        status=sample.status.value,
        is_stat=sample.is_stat,
        lab_no=request.lab_no,
        clinical_details=request.clinical_details,
        received_at=sample.received_at,
        due_at=sample.due_at,
        patient=SheetPatient(
            name=patient.name,
            sex=patient.sex,
            date_of_birth=patient.date_of_birth,
            dob_estimated=patient.dob_estimated,
            age_days=patient.age_days,
            age_years=patient.age_years,
        ),
        tests=out,
        can_edit=sample.status in ENTRY_STATUSES,
        can_verify=(sample.status is SampleStatus.RESULTED and "chief_scientist" in roles),
        can_amend=(sample.status is SampleStatus.RELEASED and "chief_scientist" in roles),
        amended=any(r.status is TestRunStatus.AMENDED for r in runs.values()),
        entered_by=sorted(
            {extras.names.get(r.entered_by, "") for r in runs.values() if r.entered_by} - {""}
        ),
        entered_at=max((r.entered_at for r in runs.values() if r.entered_at), default=None),
        verified_by=next(
            (extras.names.get(r.verified_by) for r in runs.values() if r.verified_by), None
        ),
        released_at=max((r.released_at for r in runs.values() if r.released_at), default=None),
        sent_back=extras.sent_back if sample.status is SampleStatus.IN_PROGRESS else None,
        amended_by=extras.names.get(latest.entered_by) if latest else None,
        amended_at=latest.entered_at if latest else None,
    )


def _previous(found: tuple[Result, TestRun] | None, param: EntryParameter) -> PreviousValue | None:
    if found is None:
        return None
    row, run = found
    return PreviousValue(
        value=_value_out(row, param).value,
        flag=row.flag.value if row.flag else None,
        unit=row.unit,
        released_at=run.released_at,
    )


def _float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _invalid(message: str, parameter_id: UUID) -> AppError:
    return AppError(422, "invalid_value", message, f"value:{parameter_id}")


def _parse(param: EntryParameter, raw: str) -> tuple[Decimal | None, str | None]:
    """A typed value, checked against what the parameter takes."""
    text = raw.strip()
    if param.value_type == "numeric":
        try:
            number = Decimal(text.replace(",", ""))
        except InvalidOperation as error:
            raise _invalid(f"{param.name}: enter a number.", param.id) from error
        if not number.is_finite() or abs(number) >= LARGEST:
            raise _invalid(f"{param.name}: that number is out of range.", param.id)
        return clinical.rounded(number, param.decimals), None
    if param.value_type == "choice":
        if text not in (param.choices or []):
            raise _invalid(f"{param.name}: choose one of the listed answers.", param.id)
        return None, text
    if not text:
        raise _invalid(f"{param.name}: enter a value.", param.id)
    return None, text


def _row(
    claims: AccessClaims,
    run: TestRun,
    param: EntryParameter,
    patient: _Patient,
    number: Decimal | None,
    text: str | None,
    *,
    calculated: bool,
) -> Result:
    """A new version, with the range it was judged against copied in."""
    applies = (
        clinical.pick_range(_ranges(param), patient.sex, patient.age_days)
        if number is not None
        else None
    )
    found = clinical.flag(number, applies) if number is not None else None
    return Result(
        id=uuid7(),
        lab_id=claims.lab_id,
        test_run_id=run.id,
        parameter_id=param.id,
        version=run.current_version,
        parameter_code=param.code,
        parameter_name=param.name,
        value_numeric=number,
        value_text=text,
        unit=param.unit,
        ref_low=applies.low if applies else None,
        ref_high=applies.high if applies else None,
        crit_low=applies.critical_low if applies else None,
        crit_high=applies.critical_high if applies else None,
        range_note=clinical.NO_RANGE_NOTE if number is not None and applies is None else None,
        flag=ResultFlag(found.value) if found else None,
        is_calculated=calculated,
        is_current=True,
        entered_by=claims.user_id,
    )


async def _apply(
    session: AsyncSession,
    claims: AccessClaims,
    sample_id: UUID,
    patient: _Patient,
    tests: list[EntryTest],
    runs: dict[UUID, TestRun],
    current: dict[UUID, Result],
    body: SaveResultsRequest,
    amend_reason: str | None = None,
) -> tuple[list[dict[str, Any]], dict[UUID, Result]]:
    """Typed values in, new versions out: rounded, flagged and calculated. Shared by entry
    and amendment (decision 039): an amendment's rows carry its reason, the test is
    marked amended, and what each value replaced is kept for the audit log."""
    by_id = {t.id: t for t in tests}
    changed: list[dict[str, Any]] = []
    for entry in body.tests:
        test = by_id.get(entry.test_id)
        if test is None:
            raise AppError(422, "not_on_sample", "That test isn't on this sample.")
        params = {p.id: p for p in test.parameters}
        typed: dict[UUID, tuple[Decimal | None, str | None]] = {}
        for value in entry.values:
            param = params.get(value.parameter_id)
            if param is None or param.formula:
                continue  # unknown or calculated: never typed in
            typed[param.id] = _parse(param, value.value)

        # Haematology: the differential percentages must total 100 once all are in
        # (decision 047). Judged on the values as they will stand after this save.
        standing_numbers = {
            p.code: current[p.id].value_numeric
            for p in test.parameters
            if p.id in current and current[p.id].value_numeric is not None
        }
        standing_numbers.update(
            {params[pid].code: number for pid, (number, _) in typed.items() if number is not None}
        )
        problem = clinical.differential_problem(
            {k: v for k, v in standing_numbers.items() if v is not None}
        )
        if problem:
            raise AppError(422, "differential_total", problem)

        run = runs.get(test.id)
        if run is None:
            run = TestRun(id=uuid7(), lab_id=claims.lab_id, sample_id=sample_id, test_id=test.id)
            run.current_version = 0
            run.status = TestRunStatus.PENDING
            await repository.add(session, [run])
            runs[test.id] = run

        # What changes: typed values that differ from the current ones.
        new_rows: list[Result] = []
        retired: list[UUID] = []
        replaced: dict[str, str | None] = {}  # code → the value it replaces
        next_version = run.current_version + 1
        run.current_version = next_version
        for param_id, (number, text) in typed.items():
            old = current.get(param_id)
            if old is not None and old.value_numeric == number and old.value_text == text:
                continue
            row = _row(claims, run, params[param_id], patient, number, text, calculated=False)
            row.amend_reason = amend_reason
            new_rows.append(row)
            if old is not None:
                retired.append(old.id)
                replaced[row.parameter_code] = _stored(old)

        # Calculated values from the values as they now stand.
        standing = {**current, **{r.parameter_id: r for r in new_rows}}
        inputs = _numeric_inputs(standing, test)
        for param in test.parameters:
            if not param.formula:
                continue
            worked = clinical.calculate(param.formula, inputs, patient.sex, patient.age_years)
            old = current.get(param.id)
            number = clinical.rounded(worked.value, param.decimals) if worked.value else None
            if number is None:
                if old is not None:
                    retired.append(old.id)  # its inputs changed: no stale value stays
                    replaced[param.code] = _stored(old)
                continue
            if old is not None and old.value_numeric == number:
                continue
            calc = _row(claims, run, param, patient, number, None, calculated=True)
            calc.amend_reason = amend_reason
            new_rows.append(calc)
            if old is not None:
                retired.append(old.id)
                replaced[param.code] = _stored(old)

        if not new_rows and not retired:
            run.current_version = next_version - 1  # nothing new: no empty version
            continue
        await repository.retire(session, retired)
        await repository.add(session, list(new_rows))
        for r in new_rows:
            current[r.parameter_id] = r
        # A calculated value retired without a successor is simply gone from "current".
        current = {k: v for k, v in current.items() if v.id not in retired}

        if amend_reason is not None:
            run.status = TestRunStatus.AMENDED  # the report says "Amended" (decision 039)
        elif all(p.id in current for p in test.parameters if not p.formula):
            run.status = TestRunStatus.ENTERED
            run.entered_at = datetime.now(UTC)
            run.entered_by = claims.user_id
        await session.flush()
        record: dict[str, Any] = {
            "test": test.code,
            "version": run.current_version,
            "values": {
                r.parameter_code: {
                    "value": _stored(r),
                    "flag": r.flag.value if r.flag else None,
                }
                for r in new_rows
            },
        }
        if amend_reason is not None:
            record["replaced"] = replaced
        changed.append(record)
    return changed, current


async def _critical_alerts(
    session: AsyncSession,
    claims: AccessClaims,
    sample: Any,
    request: Any,
    current: dict[UUID, Result],
) -> None:
    """A critical value opens an alert as it is saved; a corrected one withdraws it
    (FLOWS §6, decision 045). Same transaction as the values."""
    await alerts.results_saved(
        session,
        lab_id=claims.lab_id,
        actor_id=claims.user_id,
        sample_id=sample.id,
        section=sample.section,
        doctor_id=request.doctor_id,
        criticals=[
            (r.id, r.parameter_code)
            for r in current.values()
            if r.flag and r.flag.value in alerts.CRITICAL_FLAGS
        ],
    )


def _stored(row: Result) -> str | None:
    return str(row.value_numeric) if row.value_numeric is not None else row.value_text


async def save(
    claims: AccessClaims,
    sample_id: UUID,
    body: SaveResultsRequest,
    key: str | None,
    client: "ClientInfo",
) -> EntrySheet | dict[str, Any]:
    async def action() -> EntrySheet:
        sample, request, patient, tests, runs, current = await _load(
            session, claims, sample_id, lock=True
        )
        if sample.status not in ENTRY_STATUSES:
            raise AppError(409, "wrong_step", _why_closed(sample.status))
        changed, current = await _apply(
            session, claims, sample.id, patient, tests, runs, current, body
        )
        await _critical_alerts(session, claims, sample, request, current)

        complete = all(
            runs.get(t.id) is not None and runs[t.id].status is TestRunStatus.ENTERED for t in tests
        )
        if changed or (complete and sample.status is SampleStatus.IN_PROGRESS):
            # A sample sent back and saved again unchanged goes back to verification too.
            await samples.mark_results(session, claims, client, sample.id, complete=complete)
        if changed:
            criticals = [
                f"{c['test']}.{code}"
                for c in changed
                for code, v in c["values"].items()
                if v["flag"] in ("CH", "CL")
            ]
            await audit.record(
                session,
                lab_id=claims.lab_id,
                actor_type=ActorType.USER,
                actor_id=claims.user_id,
                action="result.entered",
                entity="sample",
                entity_id=sample.id,
                after={"barcode": sample.barcode, "tests": changed, "criticals": criticals},
                ip=client.ip,
            )
        return await _full_sheet(session, claims, sample_id)

    fingerprint = request_hash(["results", str(sample_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    out = result if isinstance(result, EntrySheet) else EntrySheet.model_validate(result)
    await samples.announce(claims, out.section, out.sample_id, "sample.results")
    return result


# ── Verify and release, or send back (FLOWS §5, decision 038) ────────────
def _not_ready() -> AppError:
    return AppError(409, "not_ready", "Only a sample with all its results entered can be verified.")


async def verify(
    claims: AccessClaims, sample_id: UUID, key: str | None, client: "ClientInfo"
) -> EntrySheet | dict[str, Any]:
    """A Chief Scientist of the section verifies and releases, own entries included;
    their name is recorded as the accountable verifier (ROLES.md)."""

    async def action() -> EntrySheet:
        sample, _, _, tests, runs, current = await _load(session, claims, sample_id, lock=True)
        if sample.status is not SampleStatus.RESULTED or any(
            runs.get(t.id) is None or runs[t.id].status is not TestRunStatus.ENTERED for t in tests
        ):
            raise _not_ready()
        now = datetime.now(UTC)
        for run in runs.values():
            run.status = TestRunStatus.RELEASED
            run.verified_at = now
            run.verified_by = claims.user_id
            run.released_at = now
        await session.flush()
        await samples.verify_step(session, claims, client, sample.id, "release")
        criticals = [
            r.parameter_code for r in current.values() if r.flag and r.flag.value in ("CH", "CL")
        ]
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="result.released",
            entity="sample",
            entity_id=sample.id,
            after={
                "barcode": sample.barcode,
                "tests": sorted(t.code for t in tests),
                "versions": {t.code: runs[t.id].current_version for t in tests},
                "criticals": sorted(criticals),
            },
            ip=client.ip,
        )
        # The report and messages follow from here, after commit (decision 040).
        await outbox.emit(session, claims.lab_id, "results.released", {"sample_id": str(sample.id)})
        return await _full_sheet(session, claims, sample_id)

    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(
            session, claims, key, request_hash(["verify", str(sample_id)]), action
        )
    out = result if isinstance(result, EntrySheet) else EntrySheet.model_validate(result)
    await outbox.nudge()
    await samples.announce(claims, out.section, out.sample_id, "sample.released")
    return result


async def send_back(
    claims: AccessClaims,
    sample_id: UUID,
    body: SendBackRequest,
    key: str | None,
    client: "ClientInfo",
) -> EntrySheet | dict[str, Any]:
    """Back to the bench with a note. The values stay; the scientist corrects (new
    versions) or confirms, and saves again to send it back for verification."""
    comment = body.comment.strip()

    async def action() -> EntrySheet:
        sample, _, _, _, _, _ = await _load(session, claims, sample_id, lock=True)
        if sample.status is not SampleStatus.RESULTED:
            raise _not_ready()
        await samples.verify_step(session, claims, client, sample.id, "send_back", comment)
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="result.sent_back",
            entity="sample",
            entity_id=sample.id,
            after={"barcode": sample.barcode, "comment": comment},
            ip=client.ip,
        )
        return await _full_sheet(session, claims, sample_id)

    fingerprint = request_hash(["send_back", str(sample_id), comment])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    out = result if isinstance(result, EntrySheet) else EntrySheet.model_validate(result)
    await samples.announce(claims, out.section, out.sample_id, "sample.sent_back")
    return result


# ── Amend after release (FLOWS §5.5, decision 039) ───────────────────────
async def amend(
    claims: AccessClaims,
    sample_id: UUID,
    body: AmendRequest,
    key: str | None,
    client: "ClientInfo",
) -> EntrySheet | dict[str, Any]:
    """A Chief Scientist of the section corrects a released result, with a reason. Each
    changed value is a new version carrying the reason; nothing released is overwritten.
    The patient and doctor are told "Amended result" once messaging exists (Stage 9-10)."""
    reason = body.reason.strip()

    async def action() -> EntrySheet:
        sample, request, patient, tests, runs, current = await _load(
            session, claims, sample_id, lock=True
        )
        if sample.status is not SampleStatus.RELEASED:
            raise AppError(
                409, "not_released", "Only released results are amended. Edit these at the bench."
            )
        changed, current = await _apply(
            session, claims, sample.id, patient, tests, runs, current, body, amend_reason=reason
        )
        if not changed:
            raise AppError(422, "no_change", "Nothing changed. Change a value to amend it.")
        await _critical_alerts(session, claims, sample, request, current)
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="result.amended",
            entity="sample",
            entity_id=sample.id,
            after={"barcode": sample.barcode, "reason": reason, "tests": changed},
            ip=client.ip,
        )
        # A new "Amended" report and the notices follow from here (decision 040).
        await outbox.emit(session, claims.lab_id, "results.amended", {"sample_id": str(sample.id)})
        return await _full_sheet(session, claims, sample_id)

    fingerprint = request_hash(["amend", str(sample_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    out = result if isinstance(result, EntrySheet) else EntrySheet.model_validate(result)
    await outbox.nudge()
    await samples.announce(claims, out.section, out.sample_id, "sample.amended")
    return result


# ── Critical alerts read their values from here (decision 045) ───────────
@dataclass(frozen=True)
class AlertValue:
    name: str
    value: str
    unit: str | None
    flag: str
    is_current: bool


async def alert_values(session: AsyncSession, result_ids: list[UUID]) -> dict[UUID, AlertValue]:
    rows = await repository.by_ids(session, list(set(result_ids)))
    return {
        r.id: AlertValue(
            name=r.parameter_name,
            value=_stored_plain(r),
            unit=r.unit,
            flag=r.flag.value if r.flag else "",
            is_current=r.is_current,
        )
        for r in rows
    }


def _stored_plain(row: Result) -> str:
    if row.value_numeric is None:
        return row.value_text or ""
    return format(row.value_numeric.normalize(), "f")
