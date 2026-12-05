"""Result entry (PAGES 21, decision 037): the sample's section scientists only."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import BenchOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.results import service
from app.modules.results.schemas import EntrySheet, SaveResultsRequest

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
