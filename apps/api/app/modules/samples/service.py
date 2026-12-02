"""Samples (FLOWS §3.4, decision 033): the containers a request needs.

Called by requests inside its own transaction. Collection, reception and the bench
state machine come in Stage 6; here a sample is born "awaiting collection".
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Section
from app.core.ids import uuid7
from app.modules.samples import repository
from app.modules.samples.models import Sample, SampleStatus, SampleTest

# Two letters per section on the barcode: CP1 is the first chem path container.
SECTION_CODES: dict[Section, str] = {
    Section.CHEM_PATH: "CP",
    Section.HAEMATOLOGY: "HM",
    Section.MICROBIOLOGY: "MB",
}


@dataclass(frozen=True)
class SampleItem:
    """A requested test, with what it's collected in."""

    test_id: UUID
    code: str
    section: Section
    specimen_type_id: UUID
    specimen_name: str
    container: str


@dataclass(frozen=True)
class Container:
    id: UUID
    barcode: str
    section: Section
    specimen_name: str
    container: str
    status: SampleStatus
    tests: list[str]


def group(items: list[SampleItem]) -> list[list[SampleItem]]:
    """One container per (section, specimen type), in a stable order: by section, then
    by the first test's position on the request. Each bench gets its own tube even
    when two sections take the same specimen."""
    groups: dict[tuple[Section, UUID], list[SampleItem]] = {}
    for item in items:
        groups.setdefault((item.section, item.specimen_type_id), []).append(item)
    order = list(SECTION_CODES)
    return sorted(groups.values(), key=lambda g: order.index(g[0].section))


async def create_for_request(
    session: AsyncSession,
    *,
    lab_id: UUID,
    request_id: UUID,
    lab_no: str,
    items: list[SampleItem],
    by_user: UUID | None,
) -> list[Container]:
    """The request's containers, each with its barcode (e.g. 261202-0001-CP1), its tests
    and a first "created" event in its timeline."""
    rows: list[object] = []
    counters: dict[Section, int] = {}
    containers: list[Container] = []
    for tests in group(items):
        first = tests[0]
        counters[first.section] = counters.get(first.section, 0) + 1
        sample = Sample(
            id=uuid7(),
            lab_id=lab_id,
            request_id=request_id,
            barcode=f"{lab_no}-{SECTION_CODES[first.section]}{counters[first.section]}",
            section=first.section,
            specimen_type_id=first.specimen_type_id,
            specimen_name=first.specimen_name,
            container=first.container,
            status=SampleStatus.AWAITING_COLLECTION,
        )
        rows.append(sample)
        rows.extend(
            SampleTest(lab_id=lab_id, sample_id=sample.id, test_id=t.test_id, test_code=t.code)
            for t in tests
        )
        containers.append(
            Container(
                id=sample.id,
                barcode=sample.barcode,
                section=sample.section,
                specimen_name=sample.specimen_name,
                container=sample.container,
                status=sample.status,
                tests=sorted(t.code for t in tests),
            )
        )
    await repository.add_all(session, [r for r in rows if isinstance(r, Sample)])
    await repository.add_all(session, [r for r in rows if not isinstance(r, Sample)])
    await repository.add_all(
        session,
        [
            repository.event(lab_id, c.id, SampleStatus.AWAITING_COLLECTION, by_user)
            for c in containers
        ],
    )
    return containers


async def for_requests(
    session: AsyncSession, request_ids: list[UUID]
) -> dict[UUID, list[Container]]:
    samples = await repository.for_requests(session, request_ids)
    all_ids = [s.id for rows in samples.values() for s in rows]
    codes = await repository.test_codes(session, all_ids)
    return {
        rid: [
            Container(
                id=s.id,
                barcode=s.barcode,
                section=s.section,
                specimen_name=s.specimen_name,
                container=s.container,
                status=s.status,
                tests=codes[s.id],
            )
            for s in rows
        ]
        for rid, rows in samples.items()
    }
