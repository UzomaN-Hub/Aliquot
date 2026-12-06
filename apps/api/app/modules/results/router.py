"""Result entry (PAGES 21, decision 037): the sample's section scientists only."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import BenchOnly, ChiefOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.results import service
from app.modules.results.schemas import (
    AmendRequest,
    EntrySheet,
    SaveResultsRequest,
    SendBackRequest,
)

router = APIRouter(prefix="/v1/results", tags=["results"])


@router.get("/sample/{sample_id}", summary="The entry sheet: tests, ranges, current values")
async def sheet(sample_id: UUID, claims: BenchOnly) -> EntrySheet:
    return await service.sheet(claims, sample_id)


@router.put("/sample/{sample_id}", summary="Save values: a new version, flagged by the server")
async def save(
    sample_id: UUID,
    body: SaveResultsRequest,
    request: Request,
    claims: BenchOnly,
    key: IdempotencyKey,
) -> EntrySheet | dict[str, Any]:
    return await service.save(claims, sample_id, body, key, client_info(request))


@router.post("/sample/{sample_id}/verify", summary="Verify and release (Chief Scientists)")
async def verify(
    sample_id: UUID, request: Request, claims: ChiefOnly, key: IdempotencyKey
) -> EntrySheet | dict[str, Any]:
    return await service.verify(claims, sample_id, key, client_info(request))


@router.post("/sample/{sample_id}/send-back", summary="Back to the bench, with a note")
async def send_back(
    sample_id: UUID,
    body: SendBackRequest,
    request: Request,
    claims: ChiefOnly,
    key: IdempotencyKey,
) -> EntrySheet | dict[str, Any]:
    return await service.send_back(claims, sample_id, body, key, client_info(request))


@router.post("/sample/{sample_id}/amend", summary="Amend released results, with a reason")
async def amend(
    sample_id: UUID,
    body: AmendRequest,
    request: Request,
    claims: ChiefOnly,
    key: IdempotencyKey,
) -> EntrySheet | dict[str, Any]:
    return await service.amend(claims, sample_id, body, key, client_info(request))
