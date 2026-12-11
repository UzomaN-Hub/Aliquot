"""Microbiology (decision 056). The lab's organisms, antibiotics and panels."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import CurrentUser, ManagerOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.micro import service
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
