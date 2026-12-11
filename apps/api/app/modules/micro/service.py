"""Microbiology (SCOPE.md "Medical Microbiology", decision 056).

This first part keeps the lab's own lists: organisms, antibiotics, and antibiotic
panels (the antibiotics tested together against one isolate). The Manager owns them;
scientists read them at the bench. Defaults are copied in once as a starting point;
after that they are the lab's to add to, rename and retire. Nothing is deleted.
"""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.service import request_hash
from app.modules.micro import defaults, repository
from app.modules.micro.models import Antibiotic, AntibioticPanel, Organism
from app.modules.micro.schemas import (
    AntibioticOut,
    AntibioticUpdate,
    ListsLoaded,
    MicroLists,
    NewAntibiotic,
    NewOrganism,
    OrganismOut,
    OrganismUpdate,
    PanelIn,
    PanelOut,
)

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
