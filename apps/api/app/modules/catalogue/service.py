"""Test catalogue (PAGES 29-30, FLOWS §2.4, decision 028).

Anyone signed in may read the catalogue (front desk needs prices, scientists need
units). Only a Manager changes it. Every change is audited with before and after, in
the same transaction, and is idempotent. Ranges are never deleted: a new set retires
the old one. Results copy their unit and ranges when entered (Stage 7), so editing
the catalogue never changes a reported result.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.catalogue import defaults, repository
from app.modules.catalogue.models import (
    Parameter,
    RangeSex,
    ReferenceRange,
    SpecimenType,
    Test,
    ValueType,
)
from app.modules.catalogue.schemas import (
    AddTestRequest,
    DefaultsLoaded,
    NewParameter,
    NewSpecimen,
    ParameterOut,
    RangeIn,
    RangeOut,
    ReplaceRangesRequest,
    SpecimenOut,
    TestDetail,
    TestSummary,
    UpdateParameterRequest,
    UpdateSpecimenRequest,
    UpdateTestRequest,
)
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.tenants import service as tenants

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo


def test_not_found() -> AppError:
    return AppError(404, "test_not_found", "We couldn't find that test.")


def parameter_not_found() -> AppError:
    return AppError(404, "parameter_not_found", "We couldn't find that result field.")


def _num(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _range_out(row: ReferenceRange) -> RangeOut:
    return RangeOut(
        sex=row.sex,
        age_min_days=row.age_min_days,
        age_max_days=row.age_max_days,
        low=_num(row.low),
        high=_num(row.high),
        critical_low=_num(row.critical_low),
        critical_high=_num(row.critical_high),
    )


async def _audit(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    action: str,
    entity: str,
    entity_id: UUID | None,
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
        entity=entity,
        entity_id=entity_id,
        before=before,
        after=after,
        ip=client.ip,
    )


# ── Reading ──────────────────────────────────────────────────────────────
async def list_tests(claims: AccessClaims) -> list[TestSummary]:
    async with lab_transaction(claims.lab_id) as session:
        rows = await repository.list_tests(session)
    return [
        TestSummary(
            id=test.id,
            section=test.section,
            code=test.code,
            name=test.name,
            specimen=specimen,
            price_kobo=test.price_kobo,
            tat_minutes=test.tat_minutes,
            active=test.active,
            parameter_count=count,
        )
        for test, specimen, count in rows
    ]


async def _detail(session: AsyncSession, test_id: UUID) -> TestDetail:
    test = await repository.get_test(session, test_id)
    if test is None:
        raise test_not_found()
    await session.refresh(test)  # see UPDATEs made earlier in this transaction
    specimen = await repository.get_specimen(session, test.specimen_type_id)
    params = await repository.parameters(session, test.id)
    for param in params:
        await session.refresh(param)
    ranges = await repository.current_ranges(session, [p.id for p in params])
    return TestDetail(
        id=test.id,
        section=test.section,
        code=test.code,
        name=test.name,
        specimen=specimen.name if specimen else "",
        container=specimen.container if specimen else "",
        price_kobo=test.price_kobo,
        tat_minutes=test.tat_minutes,
        active=test.active,
        parameter_count=len(params),
        parameters=[
            ParameterOut(
                id=p.id,
                code=p.code,
                name=p.name,
                unit=p.unit,
                decimals=p.decimals,
                value_type=p.value_type,
                formula=p.formula,
                choices=p.choices,
                ranges=[_range_out(r) for r in ranges[p.id]],
            )
            for p in params
        ],
    )


async def get_test(claims: AccessClaims, test_id: UUID) -> TestDetail:
    async with lab_transaction(claims.lab_id) as session:
        return await _detail(session, test_id)


# ── Aliquot's defaults (FLOWS §2.4) ──────────────────────────────────────
async def load_defaults(
    claims: AccessClaims, key: str | None, client: "ClientInfo"
) -> DefaultsLoaded | dict[str, Any]:
    """Copy the default tests for the lab's sections into its own catalogue. Safe to
    run again: tests the lab already has (by code) are left exactly as they are."""

    async def action() -> DefaultsLoaded:
        enabled = set(await tenants.enabled_sections(session, claims.lab_id))
        have = await repository.test_codes(session)
        specimens = {s.code: s for s in await repository.specimen_types(session)}
        added: list[str] = []
        skipped: list[str] = []
        for sort, test in enumerate(defaults.TESTS):
            if test.section not in enabled:
                continue
            if test.code in have:
                skipped.append(test.code)
                continue
            if test.specimen not in specimens:
                spec = next(s for s in defaults.SPECIMENS if s.code == test.specimen)
                row = SpecimenType(
                    id=uuid7(),
                    lab_id=claims.lab_id,
                    code=spec.code,
                    name=spec.name,
                    container=spec.container,
                )
                await repository.add(session, row)
                specimens[spec.code] = row
            test_id = uuid7()
            await repository.add(
                session,
                Test(
                    id=test_id,
                    lab_id=claims.lab_id,
                    section=test.section,
                    code=test.code,
                    name=test.name,
                    specimen_type_id=specimens[test.specimen].id,
                    price_kobo=None,
                    tat_minutes=test.tat_minutes,
                    sort=sort,
                    updated_by=claims.user_id,
                ),
            )
            for p_sort, param in enumerate(test.parameters):
                param_id = uuid7()
                await repository.add(
                    session,
                    Parameter(
                        id=param_id,
                        lab_id=claims.lab_id,
                        test_id=test_id,
                        code=param.code,
                        name=param.name,
                        unit=param.unit,
                        decimals=param.decimals,
                        value_type=param.value_type,
                        choices=list(param.choices) if param.choices else None,
                        formula=param.formula.value if param.formula else None,
                        sort=p_sort,
                    ),
                )
                for r in param.ranges:
                    await repository.add(
                        session,
                        ReferenceRange(
                            id=uuid7(),
                            lab_id=claims.lab_id,
                            parameter_id=param_id,
                            sex=r.sex,
                            age_min_days=r.age_min_days,
                            age_max_days=r.age_max_days,
                            low=r.number(r.low),
                            high=r.number(r.high),
                            critical_low=r.number(r.critical_low),
                            critical_high=r.number(r.critical_high),
                            created_by=claims.user_id,
                        ),
                    )
            added.append(test.code)
        if added:
            await _audit(
                session,
                claims,
                client,
                "catalogue.defaults_loaded",
                "catalogue",
                None,
                after={"added": added},
            )
        return DefaultsLoaded(added=added, already_there=skipped)

    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(
            session, claims, key, request_hash(["catalogue_defaults"]), action
        )


# ── Editing a test ───────────────────────────────────────────────────────
async def update_test(
    claims: AccessClaims,
    test_id: UUID,
    body: UpdateTestRequest,
    key: str | None,
    client: "ClientInfo",
) -> TestDetail | dict[str, Any]:
    """Name, price, turnaround time, on/off. Requests already made keep the price they
    were made with (snapshotted in Stage 5)."""

    async def action() -> TestDetail:
        test = await repository.get_test(session, test_id, lock=True)
        if test is None:
            raise test_not_found()
        changes = body.model_dump(exclude_unset=True)
        if "name" in changes and changes["name"] is not None:
            changes["name"] = changes["name"].strip()
        before = {k: getattr(test, k) for k in changes if getattr(test, k) != changes[k]}
        after = {k: changes[k] for k in before}
        if after:
            await repository.update_test(session, test_id, after | {"updated_by": claims.user_id})
            await _audit(
                session,
                claims,
                client,
                "catalogue.test_updated",
                "test",
                test_id,
                before=before,
                after=after,
            )
        return await _detail(session, test_id)

    fingerprint = request_hash(
        ["test", str(test_id), body.model_dump(mode="json", exclude_unset=True)]
    )
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def update_parameter(
    claims: AccessClaims,
    parameter_id: UUID,
    body: UpdateParameterRequest,
    key: str | None,
    client: "ClientInfo",
) -> TestDetail | dict[str, Any]:
    """Name, unit, decimals. Results already entered keep the unit they were entered
    with (snapshotted in Stage 7)."""

    async def action() -> TestDetail:
        param = await repository.get_parameter(session, parameter_id, lock=True)
        if param is None:
            raise parameter_not_found()
        changes = body.model_dump(exclude_unset=True)
        before = {k: getattr(param, k) for k in changes if getattr(param, k) != changes[k]}
        after = {k: changes[k] for k in before}
        if after:
            await repository.update_parameter(session, parameter_id, after)
            await _audit(
                session,
                claims,
                client,
                "catalogue.parameter_updated",
                "parameter",
                parameter_id,
                before=before,
                after=after,
            )
        return await _detail(session, param.test_id)

    fingerprint = request_hash(
        ["parameter", str(parameter_id), body.model_dump(mode="json", exclude_unset=True)]
    )
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


# ── Reference ranges ─────────────────────────────────────────────────────
def _ranges_invalid(message: str) -> AppError:
    return AppError(422, "ranges_invalid", message, "ranges")


def _sexes_overlap(a: RangeSex, b: RangeSex) -> bool:
    return a == b or RangeSex.ANY in (a, b)


def _ages_overlap(a: RangeIn, b: RangeIn) -> bool:
    a_end = a.age_max_days if a.age_max_days is not None else 10**9
    b_end = b.age_max_days if b.age_max_days is not None else 10**9
    return a.age_min_days < b_end and b.age_min_days < a_end


def check_ranges(ranges: list[RangeIn]) -> None:
    """Every row makes sense on its own, and no two rows could both apply to one
    patient (same or "any" sex, overlapping ages): then the flag would be ambiguous."""
    for r in ranges:
        if r.age_max_days is not None and r.age_max_days <= r.age_min_days:
            raise _ranges_invalid("Each age band must end after it starts.")
        if all(v is None for v in (r.low, r.high, r.critical_low, r.critical_high)):
            raise _ranges_invalid("Each row needs at least one limit.")
        if r.low is not None and r.high is not None and r.low > r.high:
            raise _ranges_invalid("The low limit must not be above the high limit.")
        if r.critical_low is not None and r.low is not None and r.critical_low >= r.low:
            raise _ranges_invalid("A critical low must be below the normal low limit.")
        if r.critical_high is not None and r.high is not None and r.critical_high <= r.high:
            raise _ranges_invalid("A critical high must be above the normal high limit.")
        if (
            r.critical_low is not None
            and r.critical_high is not None
            and r.critical_low >= r.critical_high
        ):
            raise _ranges_invalid("A critical low must be below the critical high.")
    for i, a in enumerate(ranges):
        for b in ranges[i + 1 :]:
            if _sexes_overlap(a.sex, b.sex) and _ages_overlap(a, b):
                raise _ranges_invalid(
                    "Two rows cover the same patients. Give each sex and age band one row."
                )


async def replace_ranges(
    claims: AccessClaims,
    parameter_id: UUID,
    body: ReplaceRangesRequest,
    key: str | None,
    client: "ClientInfo",
) -> TestDetail | dict[str, Any]:
    """The parameter's new full set of ranges. The old set is retired (kept, with who
    retired it and when), never deleted."""
    check_ranges(body.ranges)

    async def action() -> TestDetail:
        param = await repository.get_parameter(session, parameter_id, lock=True)
        if param is None:
            raise parameter_not_found()
        if param.value_type is not ValueType.NUMERIC:
            raise AppError(
                422, "not_numeric", "Only numeric results have reference ranges.", "ranges"
            )
        old = (await repository.current_ranges(session, [parameter_id]))[parameter_id]
        now = datetime.now(UTC)
        await repository.retire_ranges(session, parameter_id, at=now, by=claims.user_id)
        for r in body.ranges:
            await repository.add(
                session,
                ReferenceRange(
                    id=uuid7(),
                    lab_id=claims.lab_id,
                    parameter_id=parameter_id,
                    sex=r.sex,
                    age_min_days=r.age_min_days,
                    age_max_days=r.age_max_days,
                    low=r.low,
                    high=r.high,
                    critical_low=r.critical_low,
                    critical_high=r.critical_high,
                    created_by=claims.user_id,
                ),
            )
        await _audit(
            session,
            claims,
            client,
            "catalogue.ranges_replaced",
            "parameter",
            parameter_id,
            before={"ranges": [_range_out(r).model_dump(mode="json") for r in old]},
            after={"ranges": [r.model_dump(mode="json") for r in body.ranges]},
        )
        return await _detail(session, param.test_id)

    fingerprint = request_hash(["ranges", str(parameter_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


# ── Used by requests (inside their transaction) ──────────────────────────
@dataclass(frozen=True)
class RequestableTest:
    id: UUID
    code: str
    name: str
    section: Section
    price_kobo: int
    specimen_type_id: UUID
    specimen_name: str
    container: str


async def requestable_tests(session: AsyncSession, test_ids: list[UUID]) -> list[RequestableTest]:
    """The tests, if every one exists, is offered and has a price; else an error that
    names the first problem. A test without a price can't be requested (decision 028)."""
    found = {t.id: t for t in await repository.tests_by_id(session, test_ids)}
    specimens = {sp.id: sp for sp in await repository.specimen_types(session)}
    result: list[RequestableTest] = []
    for test_id in test_ids:
        test = found.get(test_id)
        if test is None:
            raise test_not_found()
        if not test.active:
            raise AppError(
                422, "test_not_offered", f"{test.name} is switched off in the catalogue.", "tests"
            )
        if test.price_kobo is None:
            raise AppError(
                422,
                "test_not_priced",
                f"{test.name} has no price yet. Ask your lab manager to set one.",
                "tests",
            )
        result.append(
            RequestableTest(
                id=test.id,
                code=test.code,
                name=test.name,
                section=test.section,
                price_kobo=test.price_kobo,
                specimen_type_id=test.specimen_type_id,
                specimen_name=specimens[test.specimen_type_id].name,
                container=specimens[test.specimen_type_id].container,
            )
        )
    return result


@dataclass(frozen=True)
class TestSpecimen:
    test_id: UUID
    code: str
    section: Section
    specimen_type_id: UUID
    specimen_name: str
    container: str


async def test_specimens(session: AsyncSession, test_ids: list[UUID]) -> list[TestSpecimen]:
    """What each test is collected in (no price or on/off check: for requests already
    made, e.g. working out containers for a request from before samples existed)."""
    specimens = {sp.id: sp for sp in await repository.specimen_types(session)}
    return [
        TestSpecimen(
            test_id=t.id,
            code=t.code,
            section=t.section,
            specimen_type_id=t.specimen_type_id,
            specimen_name=specimens[t.specimen_type_id].name,
            container=specimens[t.specimen_type_id].container,
        )
        for t in await repository.tests_by_id(session, test_ids)
    ]


# ── Labs add their own tests (decision 032) ──────────────────────────────
def code_taken(what: str) -> AppError:
    return AppError(409, "code_taken", f"This lab already has {what} with that code.", "code")


async def list_specimens(claims: AccessClaims) -> list[SpecimenOut]:
    async with lab_transaction(claims.lab_id) as session:
        rows = await repository.specimen_types(session)
    return [SpecimenOut(id=s.id, code=s.code, name=s.name, container=s.container) for s in rows]


async def _new_specimen(session: AsyncSession, lab_id: UUID, spec: NewSpecimen) -> SpecimenType:
    """A specimen type from a name: its code is the name in capitals ("Whole blood" →
    WHOLE_BLOOD), with a number added if that's taken."""
    base = re.sub(r"[^A-Z0-9]+", "_", spec.name.upper()).strip("_")[:16] or "SPECIMEN"
    code, n = base, 2
    while await repository.specimen_by_code(session, code) is not None:
        code, n = f"{base}_{n}", n + 1
    row = SpecimenType(
        id=uuid7(),
        lab_id=lab_id,
        code=code,
        name=spec.name.strip(),
        container=spec.container.strip(),
    )
    await repository.add(session, row)
    return row


def _parameter(lab_id: UUID, test_id: UUID, p: NewParameter, sort: int) -> Parameter:
    return Parameter(
        id=uuid7(),
        lab_id=lab_id,
        test_id=test_id,
        code=p.code,
        name=p.name.strip(),
        unit=p.unit.strip() if p.unit else None,
        decimals=p.decimals,
        value_type=p.value_type,
        choices=p.choices,
        sort=sort,
    )


async def add_test(
    claims: AccessClaims, body: AddTestRequest, key: str | None, client: "ClientInfo"
) -> TestDetail | dict[str, Any]:
    """A test the lab runs that Aliquot's defaults don't have, in any section the lab
    has switched on. Ranges are set next, in the editor."""

    async def action() -> TestDetail:
        if body.section not in await tenants.enabled_sections(session, claims.lab_id):
            raise AppError(
                422, "section_off", "That section isn't switched on for this lab.", "section"
            )
        if await repository.test_by_code(session, body.code) is not None:
            raise code_taken("a test")
        if body.new_specimen is not None:
            specimen = await _new_specimen(session, claims.lab_id, body.new_specimen)
        else:
            found = (
                await repository.get_specimen(session, body.specimen_type_id)
                if body.specimen_type_id is not None
                else None
            )
            if found is None:
                raise AppError(
                    404, "specimen_not_found", "We couldn't find that specimen type.", "specimen"
                )
            specimen = found
        test_id = uuid7()
        await repository.add(
            session,
            Test(
                id=test_id,
                lab_id=claims.lab_id,
                section=body.section,
                code=body.code,
                name=body.name.strip(),
                specimen_type_id=specimen.id,
                price_kobo=body.price_kobo,
                tat_minutes=body.tat_minutes,
                sort=await repository.last_sort(session) + 1,
                updated_by=claims.user_id,
            ),
        )
        for sort, p in enumerate(body.parameters):
            await repository.add(session, _parameter(claims.lab_id, test_id, p, sort))
        await _audit(
            session,
            claims,
            client,
            "catalogue.test_added",
            "test",
            test_id,
            after={
                "code": body.code,
                "name": body.name.strip(),
                "section": body.section.value,
                "fields": [p.code for p in body.parameters],
                "price_kobo": body.price_kobo,
            },
        )
        return await _detail(session, test_id)

    fingerprint = request_hash(["add_test", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:  # the same code added twice at the same moment
            raise code_taken("a test") from error


async def add_parameter(
    claims: AccessClaims,
    test_id: UUID,
    body: NewParameter,
    key: str | None,
    client: "ClientInfo",
) -> TestDetail | dict[str, Any]:
    """Another result field on an existing test (e.g. a new analyser reports more)."""

    async def action() -> TestDetail:
        test = await repository.get_test(session, test_id, lock=True)
        if test is None:
            raise test_not_found()
        existing = await repository.parameters(session, test_id)
        if any(p.code == body.code for p in existing):
            raise code_taken("a result field on this test")
        await repository.add(session, _parameter(claims.lab_id, test_id, body, len(existing)))
        await _audit(
            session,
            claims,
            client,
            "catalogue.parameter_added",
            "test",
            test_id,
            after={"code": body.code, "name": body.name.strip(), "type": body.value_type.value},
        )
        return await _detail(session, test_id)

    fingerprint = request_hash(["add_parameter", str(test_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)


async def tat_minutes(session: AsyncSession, test_ids: list[UUID]) -> dict[UUID, int]:
    """Each test's turnaround time, for a sample's due time at reception."""
    return {t.id: t.tat_minutes for t in await repository.tests_by_id(session, test_ids)}


@dataclass(frozen=True)
class EntryRange:
    sex: str
    age_min_days: int
    age_max_days: int | None
    low: Decimal | None
    high: Decimal | None
    critical_low: Decimal | None
    critical_high: Decimal | None


@dataclass(frozen=True)
class EntryParameter:
    id: UUID
    code: str
    name: str
    unit: str | None
    decimals: int
    value_type: str
    choices: list[str] | None
    formula: str | None
    ranges: list[EntryRange]


@dataclass(frozen=True)
class EntryTest:
    id: UUID
    code: str
    name: str
    section: Section
    parameters: list[EntryParameter]


async def entry_definitions(session: AsyncSession, test_ids: list[UUID]) -> list[EntryTest]:
    """Tests with their parameters and current ranges, in exact decimals, for result
    entry (decision 037). Inside the caller's transaction."""
    out: list[EntryTest] = []
    for test in await repository.tests_by_id(session, test_ids):
        params = await repository.parameters(session, test.id)
        ranges = await repository.current_ranges(session, [p.id for p in params])
        out.append(
            EntryTest(
                id=test.id,
                code=test.code,
                name=test.name,
                section=test.section,
                parameters=[
                    EntryParameter(
                        id=p.id,
                        code=p.code,
                        name=p.name,
                        unit=p.unit,
                        decimals=p.decimals,
                        value_type=p.value_type.value,
                        choices=p.choices,
                        formula=p.formula,
                        ranges=[
                            EntryRange(
                                sex=r.sex.value,
                                age_min_days=r.age_min_days,
                                age_max_days=r.age_max_days,
                                low=r.low,
                                high=r.high,
                                critical_low=r.critical_low,
                                critical_high=r.critical_high,
                            )
                            for r in ranges[p.id]
                        ],
                    )
                    for p in params
                ],
            )
        )
    out.sort(key=lambda t: t.code)
    return out


async def update_specimen(
    claims: AccessClaims,
    specimen_id: UUID,
    body: UpdateSpecimenRequest,
    key: str | None,
    client: "ClientInfo",
) -> SpecimenOut | dict[str, Any]:
    """The Manager names a specimen and its container as the lab's own tubes are
    labelled (decision 048). Samples already taken keep the names they were made with."""

    async def action() -> SpecimenOut:
        row = await repository.get_specimen(session, specimen_id)
        if row is None:
            raise AppError(404, "specimen_not_found", "We couldn't find that specimen type.")
        changes = {k: v.strip() for k, v in body.model_dump(exclude_unset=True).items() if v}
        before = {k: getattr(row, k) for k, v in changes.items() if getattr(row, k) != v}
        after = {k: changes[k] for k in before}
        if after:
            for field, value in after.items():
                setattr(row, field, value)
            await session.flush()
            await _audit(
                session,
                claims,
                client,
                "catalogue.specimen_updated",
                "specimen",
                specimen_id,
                before=before,
                after=after,
            )
        return SpecimenOut(id=row.id, code=row.code, name=row.name, container=row.container)

    fingerprint = request_hash(
        ["specimen", str(specimen_id), body.model_dump(mode="json", exclude_unset=True)]
    )
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(session, claims, key, fingerprint, action)
