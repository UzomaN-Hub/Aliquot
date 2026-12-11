"""Microbiology (decision 056). The lab's organisms, antibiotics and panels."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import ChiefOnly, CurrentUser, ManagerOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.micro import service
from app.modules.micro.schemas import (
    AmendWork,
    AntibioticOut,
    AntibioticUpdate,
    ListsLoaded,
    MicroLists,
    MicroSheet,
    NewAntibiotic,
    NewOrganism,
    OrganismOut,
    OrganismUpdate,
    PanelIn,
    PanelOut,
    ReadyOut,
    SaveWork,
    SendBack,
)

router = APIRouter(prefix="/v1/micro", tags=["microbiology"])


@router.get("/lists", summary="The lab's organisms, antibiotics and panels")
async def lists(claims: CurrentUser) -> MicroLists:
    return await service.lists(claims)


@router.post("/lists/defaults", summary="Copy the default lists in (safe to repeat; Manager)")
async def load_defaults(
    request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> ListsLoaded | dict[str, Any]:
    return await service.load_defaults(claims, key, client_info(request))


@router.post("/organisms", summary="Add an organism (Manager)")
async def add_organism(
    body: NewOrganism, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> OrganismOut | dict[str, Any]:
    return await service.add_organism(claims, body, key, client_info(request))


@router.patch("/organisms/{organism_id}", summary="Rename, change Gram, retire (Manager)")
async def update_organism(
    organism_id: UUID,
    body: OrganismUpdate,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> OrganismOut | dict[str, Any]:
    return await service.update_organism(claims, organism_id, body, key, client_info(request))


@router.post("/antibiotics", summary="Add an antibiotic (Manager)")
async def add_antibiotic(
    body: NewAntibiotic, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> AntibioticOut | dict[str, Any]:
    return await service.add_antibiotic(claims, body, key, client_info(request))


@router.patch("/antibiotics/{antibiotic_id}", summary="Rename, change class, retire (Manager)")
async def update_antibiotic(
    antibiotic_id: UUID,
    body: AntibioticUpdate,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> AntibioticOut | dict[str, Any]:
    return await service.update_antibiotic(claims, antibiotic_id, body, key, client_info(request))


@router.post("/panels", summary="Add an antibiotic panel (Manager)")
async def add_panel(
    body: PanelIn, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> PanelOut | dict[str, Any]:
    return await service.save_panel(claims, None, body, key, client_info(request))


@router.put("/panels/{panel_id}", summary="Replace a panel's name, antibiotics, on/off")
async def update_panel(
    panel_id: UUID, body: PanelIn, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> PanelOut | dict[str, Any]:
    return await service.save_panel(claims, panel_id, body, key, client_info(request))


# ── The work on a culture (decision 057) ─────────────────────────────────
@router.get("/samples/{sample_id}", summary="The microbiology workbench for one sample")
async def sheet(sample_id: UUID, claims: CurrentUser) -> MicroSheet:
    return await service.sheet(claims, sample_id)


@router.put(
    "/samples/{sample_id}/tests/{test_id}",
    summary="Save one test's worksheet as a new version (never edits an old one)",
)
async def save_work(
    sample_id: UUID,
    test_id: UUID,
    body: SaveWork,
    request: Request,
    claims: CurrentUser,
    key: IdempotencyKey,
) -> MicroSheet | dict[str, Any]:
    return await service.save_work(claims, sample_id, test_id, body, key, client_info(request))


@router.post("/samples/{sample_id}/ready", summary="Plates read: send for verification")
async def ready(
    sample_id: UUID, request: Request, claims: CurrentUser, key: IdempotencyKey
) -> ReadyOut | dict[str, Any]:
    return await service.ready(claims, sample_id, key, client_info(request))


# ── Reports: preliminary, final, amended (decision 059) ──────────────────
@router.post("/samples/{sample_id}/preliminary", summary="Send a preliminary report (Chief)")
async def preliminary(
    sample_id: UUID, request: Request, claims: ChiefOnly, key: IdempotencyKey
) -> MicroSheet | dict[str, Any]:
    return await service.preliminary(claims, sample_id, key, client_info(request))


@router.post("/samples/{sample_id}/release", summary="Verify and release the final report")
async def release(
    sample_id: UUID, request: Request, claims: ChiefOnly, key: IdempotencyKey
) -> MicroSheet | dict[str, Any]:
    return await service.release(claims, sample_id, key, client_info(request))


@router.post("/samples/{sample_id}/send-back", summary="Back to the bench with a note (Chief)")
async def send_back(
    sample_id: UUID, body: SendBack, request: Request, claims: ChiefOnly, key: IdempotencyKey
) -> MicroSheet | dict[str, Any]:
    return await service.send_back(claims, sample_id, body, key, client_info(request))


@router.put(
    "/samples/{sample_id}/tests/{test_id}/amend",
    summary="Amend a released report: a new version with its reason (Chief)",
)
async def amend(
    sample_id: UUID,
    test_id: UUID,
    body: AmendWork,
    request: Request,
    claims: ChiefOnly,
    key: IdempotencyKey,
) -> MicroSheet | dict[str, Any]:
    return await service.amend(claims, sample_id, test_id, body, key, client_info(request))
