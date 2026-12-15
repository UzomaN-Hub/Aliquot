"""Microbiology (SCOPE.md "Medical Microbiology").

- The lab's own lists (decision 056): organisms, antibiotics, and antibiotic panels
  (the antibiotics tested together against one isolate). The Manager owns them;
  scientists read them at the bench. Defaults are a starting point; nothing is deleted.
- The work on a culture (decision 057): macroscopy, microscopy, Gram stain and the
  culture, recorded over days. Each save keeps the whole worksheet as a new version;
  no version is ever changed. When every test's plates are read, the sample goes to
  verification.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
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
from app.modules.catalogue import service as catalogue
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.micro import defaults, repository
from app.modules.micro.models import (
    Antibiotic,
    AntibioticPanel,
    MicroReport,
    MicroStage,
    MicroStatus,
    MicroVersion,
    Organism,
)
from app.modules.micro.schemas import (
    AmendWork,
    AntibioticOut,
    AntibioticUpdate,
    ListsLoaded,
    MicroLists,
    MicroSheet,
    MicroTestOut,
    MicroWork,
    NewAntibiotic,
    NewOrganism,
    OrganismOut,
    OrganismUpdate,
    PanelIn,
    PanelOut,
    ReadyOut,
    SaveWork,
    SendBack,
    VersionOut,
)
from app.modules.outbox import service as outbox
from app.modules.patients import service as patients
from app.modules.requests import service as requests
from app.modules.samples import service as samples
from app.modules.samples.service import EntrySample, SampleStatus
from app.modules.staff import service as staff

if TYPE_CHECKING:
    from app.modules.auth.service import ClientInfo

LIST_READERS = frozenset({"manager", "chief_scientist", "lab_scientist"})


def _readers(claims: AccessClaims) -> None:
    if not LIST_READERS & set(claims.roles):
        raise AppError(403, "forbidden", "These lists are for the Manager and the scientists.")


def name_taken(what: str) -> AppError:
    return AppError(409, "name_taken", f"This lab already has {what} with that name.", "name")


async def _audit(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    action: str,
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
        entity="micro_list",
        entity_id=entity_id,
        before=before,
        after=after,
        ip=client.ip,
    )


def _organism(row: Organism) -> OrganismOut:
    return OrganismOut(id=row.id, name=row.name, gram=row.gram, active=row.active)


def _antibiotic(row: Antibiotic) -> AntibioticOut:
    return AntibioticOut(id=row.id, name=row.name, drug_class=row.class_, active=row.active)


async def _lists(session: AsyncSession) -> MicroLists:
    items = await repository.panel_items(session)
    return MicroLists(
        organisms=[_organism(o) for o in await repository.organisms(session)],
        antibiotics=[_antibiotic(a) for a in await repository.antibiotics(session)],
        panels=[
            PanelOut(id=p.id, name=p.name, active=p.active, antibiotic_ids=items.get(p.id, []))
            for p in await repository.panels(session)
        ],
    )


async def lists(claims: AccessClaims) -> MicroLists:
    _readers(claims)
    async with lab_transaction(claims.lab_id) as session:
        return await _lists(session)


async def load_defaults(
    claims: AccessClaims, key: str | None, client: "ClientInfo"
) -> ListsLoaded | dict[str, Any]:
    """Copy the default organisms, antibiotics and panels in. Safe to repeat: a name
    the lab already has (in any case) is left exactly as it is."""

    async def action() -> ListsLoaded:
        have_org = {o.name.lower() for o in await repository.organisms(session)}
        have_ab = {a.name.lower(): a.id for a in await repository.antibiotics(session)}
        have_panels = {p.name.lower() for p in await repository.panels(session)}
        added = {"organisms": 0, "antibiotics": 0, "panels": 0}
        for name, gram in defaults.ORGANISMS:
            if name.lower() not in have_org:
                await repository.add(
                    session, Organism(id=uuid7(), lab_id=claims.lab_id, name=name, gram=gram)
                )
                added["organisms"] += 1
        for name, drug_class in defaults.ANTIBIOTICS:
            if name.lower() not in have_ab:
                row = Antibiotic(id=uuid7(), lab_id=claims.lab_id, name=name, class_=drug_class)
                await repository.add(session, row)
                have_ab[name.lower()] = row.id
                added["antibiotics"] += 1
        for name, members in defaults.PANELS:
            if name.lower() in have_panels:
                continue
            panel = AntibioticPanel(id=uuid7(), lab_id=claims.lab_id, name=name)
            await repository.add(session, panel)
            await repository.replace_panel_items(
                session, claims.lab_id, panel.id, [have_ab[m.lower()] for m in members]
            )
            added["panels"] += 1
        if any(added.values()):
            await _audit(session, claims, client, "micro.lists_loaded", None, after=added)
        return ListsLoaded(**added)

    async with lab_transaction(claims.lab_id) as session:
        return await idempotency.run_once(
            session, claims, key, request_hash(["micro-defaults"]), action
        )


async def add_organism(
    claims: AccessClaims, body: NewOrganism, key: str | None, client: "ClientInfo"
) -> OrganismOut | dict[str, Any]:
    name = body.name.strip()

    async def action() -> OrganismOut:
        if await repository.name_taken(session, Organism, name, None):
            raise name_taken("an organism")
        row = Organism(id=uuid7(), lab_id=claims.lab_id, name=name, gram=body.gram)
        await repository.add(session, row)
        await _audit(
            session,
            claims,
            client,
            "micro.organism_added",
            row.id,
            after={"name": name, "gram": body.gram},
        )
        return _organism(row)

    fingerprint = request_hash(["micro-organism", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:  # the same name added twice at the same moment
            raise name_taken("an organism") from error


async def update_organism(
    claims: AccessClaims,
    organism_id: UUID,
    body: OrganismUpdate,
    key: str | None,
    client: "ClientInfo",
) -> OrganismOut | dict[str, Any]:
    sent = body.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in sent:
        sent["name"] = sent["name"].strip()

    async def action() -> OrganismOut:
        row = await repository.get_organism(session, organism_id)
        if row is None:
            raise AppError(404, "not_found", "We couldn't find that organism.")
        if "name" in sent and await repository.name_taken(session, Organism, sent["name"], row.id):
            raise name_taken("an organism")
        before = {k: getattr(row, k) for k in sent if getattr(row, k) != sent[k]}
        after = {k: sent[k] for k in before}
        if after:
            for k, v in after.items():
                setattr(row, k, v)
            await session.flush()
            await _audit(
                session,
                claims,
                client,
                "micro.organism_updated",
                row.id,
                before=before | {"name": row.name} if "name" not in before else before,
                after=after,
            )
        return _organism(row)

    fingerprint = request_hash(["micro-organism", str(organism_id), sent])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:
            raise name_taken("an organism") from error


async def add_antibiotic(
    claims: AccessClaims, body: NewAntibiotic, key: str | None, client: "ClientInfo"
) -> AntibioticOut | dict[str, Any]:
    name, drug_class = body.name.strip(), body.drug_class.strip()

    async def action() -> AntibioticOut:
        if await repository.name_taken(session, Antibiotic, name, None):
            raise name_taken("an antibiotic")
        row = Antibiotic(id=uuid7(), lab_id=claims.lab_id, name=name, class_=drug_class)
        await repository.add(session, row)
        await _audit(
            session,
            claims,
            client,
            "micro.antibiotic_added",
            row.id,
            after={"name": name, "drug_class": drug_class},
        )
        return _antibiotic(row)

    fingerprint = request_hash(["micro-antibiotic", body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:
            raise name_taken("an antibiotic") from error


async def update_antibiotic(
    claims: AccessClaims,
    antibiotic_id: UUID,
    body: AntibioticUpdate,
    key: str | None,
    client: "ClientInfo",
) -> AntibioticOut | dict[str, Any]:
    sent = body.model_dump(exclude_unset=True, exclude_none=True)
    for field in ("name", "drug_class"):
        if field in sent:
            sent[field] = sent[field].strip()

    async def action() -> AntibioticOut:
        row = await repository.get_antibiotic(session, antibiotic_id)
        if row is None:
            raise AppError(404, "not_found", "We couldn't find that antibiotic.")
        if "name" in sent and await repository.name_taken(
            session, Antibiotic, sent["name"], row.id
        ):
            raise name_taken("an antibiotic")
        current = {"name": row.name, "drug_class": row.class_, "active": row.active}
        before = {k: current[k] for k in sent if current[k] != sent[k]}
        after = {k: sent[k] for k in before}
        if after:
            row.name = after.get("name", row.name)
            row.class_ = after.get("drug_class", row.class_)
            row.active = after.get("active", row.active)
            await session.flush()
            await _audit(
                session,
                claims,
                client,
                "micro.antibiotic_updated",
                row.id,
                before=before | {"name": current["name"]} if "name" not in before else before,
                after=after,
            )
        return _antibiotic(row)

    fingerprint = request_hash(["micro-antibiotic", str(antibiotic_id), sent])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:
            raise name_taken("an antibiotic") from error


async def save_panel(
    claims: AccessClaims,
    panel_id: UUID | None,
    body: PanelIn,
    key: str | None,
    client: "ClientInfo",
) -> PanelOut | dict[str, Any]:
    """Add a panel (panel_id None) or replace one's name, antibiotics and on/off."""
    name = body.name.strip()
    members = list(dict.fromkeys(body.antibiotic_ids))  # in order, each once

    async def action() -> PanelOut:
        if await repository.antibiotic_ids(session, members) != set(members):
            raise AppError(422, "unknown_antibiotic", "Pick antibiotics from your own list.")
        if await repository.name_taken(session, AntibioticPanel, name, panel_id):
            raise name_taken("a panel")
        if panel_id is None:
            panel = AntibioticPanel(id=uuid7(), lab_id=claims.lab_id, name=name, active=body.active)
            await repository.add(session, panel)
            before: dict[str, Any] | None = None
        else:
            found = await repository.get_panel(session, panel_id)
            if found is None:
                raise AppError(404, "not_found", "We couldn't find that panel.")
            panel = found
            old = (await repository.panel_items(session)).get(panel.id, [])
            before = {
                "name": panel.name,
                "active": panel.active,
                "antibiotics": await _names(session, old),
            }
            panel.name, panel.active = name, body.active
        await repository.replace_panel_items(session, claims.lab_id, panel.id, members)
        await _audit(
            session,
            claims,
            client,
            "micro.panel_added" if panel_id is None else "micro.panel_updated",
            panel.id,
            before=before,
            after={
                "name": name,
                "active": body.active,
                "antibiotics": await _names(session, members),
            },
        )
        return PanelOut(id=panel.id, name=panel.name, active=panel.active, antibiotic_ids=members)

    fingerprint = request_hash(["micro-panel", str(panel_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency.run_once(session, claims, key, fingerprint, action)
        except IntegrityError as error:
            raise name_taken("a panel") from error


async def _names(session: AsyncSession, antibiotic_ids: list[UUID]) -> list[str]:
    """Names for the audit log, in panel order: ids mean nothing to a reader."""
    names = {a.id: a.name for a in await repository.antibiotics(session)}
    return [names[a] for a in antibiotic_ids if a in names]


# ── The work on a culture (decision 057) ─────────────────────────────────
# Work can be saved while the sample is on the bench or waiting for verification.
ON_BENCH = (SampleStatus.RECEIVED, SampleStatus.IN_PROGRESS, SampleStatus.RESULTED)


def stage_of(work: MicroWork) -> MicroStage:
    """How far the work has gone: the furthest step with something recorded."""
    if any(s.result for i in work.isolates for s in i.susceptibilities):
        return MicroStage.SENSITIVITY
    if work.isolates:
        return MicroStage.IDENTIFICATION
    if work.culture.result != "pending":
        return MicroStage.CULTURE
    return MicroStage.MICROSCOPY


GROWS = ("growth", "mixed_growth")


def not_ready(work: MicroWork) -> None:
    """What still stops a culture going to verification once its plates are read."""
    if work.culture.result == "growth" and not work.isolates:
        raise AppError(
            409,
            "no_organism",
            "The culture grew: add the organism before sending it for verification.",
        )
    for isolate in work.isolates:
        unread = [s.antibiotic for s in isolate.susceptibilities if s.result is None]
        if unread:
            raise AppError(
                409,
                "sensitivity_not_read",
                f"Read or remove {', '.join(unread[:3])}{'…' if len(unread) > 3 else ''} "
                f"for {isolate.organism}.",
            )


async def _checked(session: AsyncSession, work: MicroWork) -> MicroWork:
    """The worksheet as it will be stored: organisms and antibiotics must be the lab's
    own, and their names are copied in from the lab's lists (decision 058)."""
    if work.isolates and work.culture.result not in GROWS:
        raise AppError(
            422,
            "isolate_without_growth",
            "Set the culture result to growth before adding organisms.",
        )
    organisms = {o.id: o for o in await repository.organisms(session)}
    antibiotics = {a.id: a for a in await repository.antibiotics(session)}
    isolates = []
    for isolate in work.isolates:
        organism = organisms.get(isolate.organism_id)
        if organism is None:
            raise AppError(422, "unknown_organism", "Pick the organism from your lab's list.")
        seen: set[UUID] = set()
        lines = []
        for line in isolate.susceptibilities:
            antibiotic = antibiotics.get(line.antibiotic_id)
            if antibiotic is None:
                raise AppError(422, "unknown_antibiotic", "Pick antibiotics from your lab's list.")
            if line.antibiotic_id in seen:
                raise AppError(
                    422,
                    "antibiotic_twice",
                    f"{antibiotic.name} is listed twice for {organism.name}.",
                )
            seen.add(line.antibiotic_id)
            lines.append(line.model_copy(update={"antibiotic": antibiotic.name}))
        isolates.append(
            isolate.model_copy(
                update={"organism": organism.name, "gram": organism.gram, "susceptibilities": lines}
            )
        )
    return work.model_copy(update={"isolates": isolates})


def _micro_only(sample: EntrySample) -> None:
    if sample.section is not Section.MICROBIOLOGY:
        raise AppError(409, "not_micro", "This sample isn't a microbiology sample.")


def _on_bench(sample: EntrySample) -> None:
    if sample.status in ON_BENCH:
        return
    if sample.status in (SampleStatus.AWAITING_COLLECTION, SampleStatus.COLLECTED):
        raise AppError(409, "wrong_step", "Receive the sample before recording work on it.")
    if sample.status is SampleStatus.REJECTED:
        raise AppError(
            409, "wrong_step", "This sample was rejected. Its recollection has a new barcode."
        )
    raise AppError(409, "wrong_step", "This sample's report has been released.")


async def _sheet(session: AsyncSession, sample: EntrySample) -> MicroSheet:
    request = await requests.for_bench(session, sample.request_id)
    patient = await patients.patient_for_label(session, request.patient_id)
    tests = await catalogue.entry_definitions(session, sample.test_ids)
    reports = {r.test_id: r for r in await repository.reports_for_sample(session, sample.id)}
    history = await repository.versions(session, [r.id for r in reports.values()])
    people = await staff.names(
        session,
        [v.entered_by for v in history]
        + [p for r in reports.values() for p in (r.preliminary_by, r.verified_by) if p],
    )
    by_report: dict[UUID, list[MicroVersion]] = {}
    for v in history:
        by_report.setdefault(v.report_id, []).append(v)

    def test_out(test_id: UUID, code: str, name: str) -> MicroTestOut:
        report = reports.get(test_id)
        versions = by_report.get(report.id, []) if report else []
        current = versions[0] if versions else None
        return MicroTestOut(
            test_id=test_id,
            code=code,
            name=name,
            status=report.status.value if report else "in_progress",
            stage=report.stage.value if report else MicroStage.MICROSCOPY.value,
            version=report.current_version if report else 0,
            work=MicroWork.model_validate(current.work) if current else MicroWork(),
            history=[
                VersionOut(
                    version=v.version,
                    stage=v.stage.value,
                    entered_by=people.get(v.entered_by, "A former staff member"),
                    entered_at=v.entered_at,
                    reason=v.reason,
                )
                for v in versions
            ],
            preliminary_at=report.preliminary_at if report else None,
            preliminary_by=people.get(report.preliminary_by)
            if report and report.preliminary_by
            else None,
            verified_by=people.get(report.verified_by) if report and report.verified_by else None,
            released_at=report.released_at if report else None,
        )

    return MicroSheet(
        sample_id=sample.id,
        barcode=sample.barcode,
        section=sample.section,
        status=sample.status.value,
        is_stat=sample.is_stat,
        specimen_name=sample.specimen_name,
        received_at=sample.received_at,
        due_at=sample.due_at,
        lab_no=request.lab_no,
        clinical_details=request.clinical_details,
        patient_name=f"{patient.surname.upper()}, {patient.other_names}",
        sex=patient.sex.value,
        date_of_birth=patient.date_of_birth,
        tests=[test_out(t.id, t.code, t.name) for t in tests],
    )


async def sheet(claims: AccessClaims, sample_id: UUID) -> MicroSheet:
    """The microbiology workbench for one sample: its section's scientists only."""
    async with lab_transaction(claims.lab_id) as session:
        sample = await samples.for_entry(session, claims, sample_id)
        _micro_only(sample)
        return await _sheet(session, sample)


async def save_work(
    claims: AccessClaims,
    sample_id: UUID,
    test_id: UUID,
    body: SaveWork,
    key: str | None,
    client: "ClientInfo",
) -> MicroSheet | dict[str, Any]:
    """Save the worksheet of one test as a new version. Refused if someone else saved
    since it was opened (`expected_version`), so nobody overwrites a colleague's
    reading without seeing it."""

    async def action() -> MicroSheet:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        _on_bench(sample)
        if test_id not in sample.test_ids:
            raise AppError(404, "not_found", "That test isn't on this sample.")
        reports = {
            r.test_id: r for r in await repository.reports_for_sample(session, sample.id, lock=True)
        }
        report = reports.get(test_id)
        if body.expected_version != (report.current_version if report else 0):
            raise AppError(
                409,
                "changed",
                "Someone saved this test since you opened it. Reload to see their work first.",
            )
        now = datetime.now(UTC)
        if report is None:
            report = MicroReport(
                id=uuid7(), lab_id=claims.lab_id, sample_id=sample.id, test_id=test_id
            )
            await repository.add(session, report)
        checked = await _checked(session, body.work)
        stage = stage_of(checked)
        version = report.current_version + 1
        await repository.add(
            session,
            MicroVersion(
                id=uuid7(),
                lab_id=claims.lab_id,
                report_id=report.id,
                version=version,
                stage=stage,
                work=checked.model_dump(mode="json"),
                entered_by=claims.user_id,
            ),
        )
        report.current_version, report.stage, report.updated_at = version, stage, now
        await session.flush()
        await samples.mark_results(session, claims, client, sample.id, complete=False)
        code = next(t.code for t in await catalogue.entry_definitions(session, [test_id]))
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="micro_work.saved",
            entity="sample",
            entity_id=sample.id,
            after={
                "barcode": sample.barcode,
                "test": code,
                "version": version,
                "stage": stage.value,
            },
            ip=client.ip,
        )
        return await _sheet(session, await samples.for_entry(session, claims, sample.id))

    fingerprint = request_hash(
        ["micro-work", str(sample_id), str(test_id), body.model_dump(mode="json")]
    )
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    out = result if isinstance(result, MicroSheet) else MicroSheet.model_validate(result)
    await samples.announce(claims, out.section, out.sample_id, "sample.results")
    return result


async def ready(
    claims: AccessClaims, sample_id: UUID, key: str | None, client: "ClientInfo"
) -> ReadyOut | dict[str, Any]:
    """Every test's plates are read: the sample goes to a Chief Scientist to verify."""

    async def action() -> ReadyOut:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        _on_bench(sample)
        reports = await repository.reports_for_sample(session, sample.id)
        by_test = {r.test_id: r for r in reports}
        latest: dict[UUID, MicroVersion] = {}
        for v in await repository.versions(session, [r.id for r in reports]):
            latest.setdefault(v.report_id, v)  # newest first: the first is current
        for test_id in sample.test_ids:
            report = by_test.get(test_id)
            saved = latest.get(report.id) if report else None
            work = MicroWork.model_validate(saved.work) if saved else None
            if work is None or work.culture.result == "pending":
                raise AppError(
                    409,
                    "culture_not_read",
                    "Read every test's culture before sending it for verification.",
                )
            not_ready(work)
        status = await samples.mark_results(session, claims, client, sample.id, complete=True)
        return ReadyOut(status=status.value)

    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(
            session, claims, key, request_hash(["micro-ready", str(sample_id)]), action
        )
    await samples.announce(claims, Section.MICROBIOLOGY, sample_id, "sample.results")
    return result


# ── Reports: preliminary, final, amended (decision 059) ──────────────────
async def _current(
    session: AsyncSession, sample: EntrySample
) -> list[tuple[UUID, MicroReport | None, MicroVersion | None]]:
    """Each test on the sample with its report and current version (if any work)."""
    reports = await repository.reports_for_sample(session, sample.id, lock=True)
    by_test = {r.test_id: r for r in reports}
    latest: dict[UUID, MicroVersion] = {}
    for v in await repository.versions(session, [r.id for r in reports]):
        latest.setdefault(v.report_id, v)
    out = []
    for test_id in sample.test_ids:
        report = by_test.get(test_id)
        out.append((test_id, report, latest.get(report.id) if report else None))
    return out


async def preliminary(
    claims: AccessClaims, sample_id: UUID, key: str | None, client: "ClientInfo"
) -> MicroSheet | dict[str, Any]:
    """A preliminary report while the culture grows (FLOWS §4: e.g. the Gram stain on
    day one, "culture in progress"). May be sent again as the work moves on; each makes
    a new PDF. The final report replaces it."""

    async def action() -> MicroSheet:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        _on_bench(sample)
        current = await _current(session, sample)
        if any(v is None for _, _, v in current):
            raise AppError(
                409,
                "nothing_to_report",
                "Save some work on every test before a preliminary report.",
            )
        now = datetime.now(UTC)
        for _, report, _ in current:
            if report is None:  # can't happen: every test has work (checked above)
                continue
            report.status = MicroStatus.PRELIMINARY
            report.preliminary_at, report.preliminary_by = now, claims.user_id
            report.updated_at = now
        await session.flush()
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="micro_work.preliminary_released",
            entity="sample",
            entity_id=sample.id,
            after={
                "barcode": sample.barcode,
                "versions": {str(t): v.version for t, _, v in current if v},
            },
            ip=client.ip,
        )
        await outbox.emit(
            session, claims.lab_id, "micro.preliminary", {"sample_id": str(sample.id)}
        )
        return await _sheet(session, sample)

    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(
            session, claims, key, request_hash(["micro-preliminary", str(sample_id)]), action
        )
    await outbox.nudge()
    return result


async def release(
    claims: AccessClaims, sample_id: UUID, key: str | None, client: "ClientInfo"
) -> MicroSheet | dict[str, Any]:
    """A Chief Scientist of the section verifies and releases the final report (own work
    included; they are named as the verifier). After this the work is locked: changes
    are amendments, with a reason."""

    async def action() -> MicroSheet:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        if sample.status is not SampleStatus.RESULTED:
            raise AppError(409, "not_ready", "Only a sample sent for verification can be released.")
        current = await _current(session, sample)
        for _, _, v in current:
            work = MicroWork.model_validate(v.work) if v else None
            if work is None or work.culture.result == "pending":
                raise AppError(409, "culture_not_read", "Every test's culture must be read.")
            not_ready(work)
        now = datetime.now(UTC)
        for _, report, _ in current:
            if report is None:  # can't happen: every test has work (checked above)
                continue
            report.status = MicroStatus.FINAL
            report.verified_at, report.verified_by, report.released_at = now, claims.user_id, now
            report.updated_at = now
        await session.flush()
        await samples.verify_step(session, claims, client, sample.id, "release")
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="micro_work.released",
            entity="sample",
            entity_id=sample.id,
            after={
                "barcode": sample.barcode,
                "versions": {str(t): v.version for t, _, v in current if v},
            },
            ip=client.ip,
        )
        await outbox.emit(session, claims.lab_id, "results.released", {"sample_id": str(sample.id)})
        return await _sheet(session, await samples.for_entry(session, claims, sample.id))

    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(
            session, claims, key, request_hash(["micro-release", str(sample_id)]), action
        )
    await outbox.nudge()
    await samples.announce(claims, Section.MICROBIOLOGY, sample_id, "sample.released")
    return result


async def send_back(
    claims: AccessClaims, sample_id: UUID, body: SendBack, key: str | None, client: "ClientInfo"
) -> MicroSheet | dict[str, Any]:
    """Back to the bench with the Chief Scientist's note (like chemistry, decision 038)."""

    async def action() -> MicroSheet:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        if sample.status is not SampleStatus.RESULTED:
            raise AppError(409, "not_ready", "Only a sample sent for verification can go back.")
        await samples.verify_step(
            session, claims, client, sample.id, "send_back", body.note.strip()
        )
        return await _sheet(session, await samples.for_entry(session, claims, sample.id))

    fingerprint = request_hash(["micro-send-back", str(sample_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    await samples.announce(claims, Section.MICROBIOLOGY, sample_id, "sample.sent_back")
    return result


async def amend(
    claims: AccessClaims,
    sample_id: UUID,
    test_id: UUID,
    body: AmendWork,
    key: str | None,
    client: "ClientInfo",
) -> MicroSheet | dict[str, Any]:
    """A correction after the final report: a new version with its reason, and an
    amended report that names what it replaces (never an edit, decision 059)."""

    async def action() -> MicroSheet:
        sample = await samples.for_entry(session, claims, sample_id, lock=True)
        _micro_only(sample)
        if sample.status is not SampleStatus.RELEASED:
            raise AppError(409, "not_released", "Only a released report is amended.")
        current = {t: (r, v) for t, r, v in await _current(session, sample)}
        if test_id not in current:
            raise AppError(404, "not_found", "That test isn't on this sample.")
        report, _ = current[test_id]
        if report is None:
            raise AppError(404, "not_found", "That test has no work to amend.")
        if body.expected_version != report.current_version:
            raise AppError(
                409,
                "changed",
                "Someone saved this test since you opened it. Reload to see their work first.",
            )
        checked = await _checked(session, body.work)
        if checked.culture.result == "pending":
            raise AppError(422, "culture_not_read", "An amended report needs the culture read.")
        not_ready(checked)
        version = report.current_version + 1
        stage = stage_of(checked)
        await repository.add(
            session,
            MicroVersion(
                id=uuid7(),
                lab_id=claims.lab_id,
                report_id=report.id,
                version=version,
                stage=stage,
                work=checked.model_dump(mode="json"),
                entered_by=claims.user_id,
                reason=body.reason.strip(),
            ),
        )
        now = datetime.now(UTC)
        report.current_version, report.stage, report.status = version, stage, MicroStatus.AMENDED
        report.updated_at = now
        await session.flush()
        code = next(t.code for t in await catalogue.entry_definitions(session, [test_id]))
        await audit.record(
            session,
            lab_id=claims.lab_id,
            actor_type=ActorType.USER,
            actor_id=claims.user_id,
            action="micro_work.amended",
            entity="sample",
            entity_id=sample.id,
            after={
                "barcode": sample.barcode,
                "test": code,
                "version": version,
                "reason": body.reason.strip(),
            },
            ip=client.ip,
        )
        await outbox.emit(session, claims.lab_id, "results.amended", {"sample_id": str(sample.id)})
        return await _sheet(session, sample)

    fingerprint = request_hash(
        ["micro-amend", str(sample_id), str(test_id), body.model_dump(mode="json")]
    )
    async with lab_transaction(claims.lab_id) as session:
        result = await idempotency.run_once(session, claims, key, fingerprint, action)
    await outbox.nudge()
    await samples.announce(claims, Section.MICROBIOLOGY, sample_id, "sample.amended")
    return result


# ── What the PDF shows (the worker, inside the lab's RLS) ────────────────
@dataclass(frozen=True)
class ReportTest:
    code: str
    name: str
    work: MicroWork
    reasons: list[str]  # amendment reasons, oldest first


@dataclass(frozen=True)
class MicroReportData:
    sample: EntrySample
    tests: list[ReportTest]
    entered_by: list[str]
    preliminary_by: str | None
    preliminary_at: datetime | None
    verified_by: str | None
    released_at: datetime | None
    amended_by: str | None
    amended_at: datetime | None
    amended: bool


async def report_data(session: AsyncSession, sample_id: UUID) -> MicroReportData:
    """Everything a microbiology PDF prints, read fresh by the worker (decision 059)."""
    sample = await samples.for_report(session, sample_id)
    tests = {t.id: t for t in await catalogue.entry_definitions(session, sample.test_ids)}
    reports = await repository.reports_for_sample(session, sample.id)
    history = await repository.versions(session, [r.id for r in reports])
    people = await staff.names(
        session,
        [v.entered_by for v in history]
        + [p for r in reports for p in (r.preliminary_by, r.verified_by) if p],
    )
    by_report: dict[UUID, list[MicroVersion]] = {}
    for v in history:
        by_report.setdefault(v.report_id, []).append(v)  # newest first
    out: list[ReportTest] = []
    entered: list[str] = []
    amendments: list[MicroVersion] = []
    for report in sorted(reports, key=lambda r: tests[r.test_id].code):
        versions = by_report.get(report.id, [])
        if not versions:
            continue
        for v in reversed(versions):
            name = people.get(v.entered_by, "A former staff member")
            if v.reason is None and name not in entered:
                entered.append(name)
            if v.reason is not None:
                amendments.append(v)
        out.append(
            ReportTest(
                code=tests[report.test_id].code,
                name=tests[report.test_id].name,
                work=MicroWork.model_validate(versions[0].work),
                reasons=[v.reason for v in reversed(versions) if v.reason],
            )
        )
    first = reports[0] if reports else None
    last_amendment = max(amendments, key=lambda v: v.entered_at) if amendments else None
    return MicroReportData(
        sample=sample,
        tests=out,
        entered_by=entered,
        preliminary_by=people.get(first.preliminary_by) if first and first.preliminary_by else None,
        preliminary_at=first.preliminary_at if first else None,
        verified_by=people.get(first.verified_by) if first and first.verified_by else None,
        released_at=first.released_at if first else None,
        amended_by=people.get(last_amendment.entered_by) if last_amendment else None,
        amended_at=last_amendment.entered_at if last_amendment else None,
        amended=last_amendment is not None,
    )
