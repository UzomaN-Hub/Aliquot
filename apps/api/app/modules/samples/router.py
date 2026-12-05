"""Samples (PAGES.md 19, FLOWS §3.5 and §4.1, decision 035).

Front Desk marks samples collected; the section's Lab and Chief Scientists receive or
reject them. Anyone signed in can look a barcode up (it holds no patient data).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.core.enums import Section
from app.modules.auth.dependencies import (
    BenchOnly,
    ChiefOnly,
    CurrentUser,
    FrontDeskOnly,
    client_info,
)
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.samples import service
from app.modules.samples.schemas import CollectRequest, RejectRequest, SampleOut, WorklistOut

router = APIRouter(prefix="/v1/samples", tags=["samples"])


@router.get("/worklist", summary="A section's received samples: STAT first, then due")
async def worklist(section: Section, claims: BenchOnly) -> WorklistOut:
    return await service.worklist(claims, section)


@router.get("/verification", summary="A section's resulted samples, waiting to be verified")
async def verification_queue(section: Section, claims: ChiefOnly) -> WorklistOut:
    return await service.verification_queue(claims, section)


@router.get("/barcode/{barcode}", summary="The sample behind a scanned barcode")
async def find(barcode: str, claims: CurrentUser) -> SampleOut:
    return await service.find(claims, barcode)


@router.post("/{sample_id}/collect", summary="Front Desk: the sample was taken")
async def collect(
    sample_id: UUID,
    body: CollectRequest,
    request: Request,
    claims: FrontDeskOnly,
    key: IdempotencyKey,
) -> SampleOut | dict[str, Any]:
    return await service.collect(claims, sample_id, body, key, client_info(request))


@router.post("/{sample_id}/receive", summary="The section has the sample; its TAT clock starts")
async def receive(
    sample_id: UUID, request: Request, claims: BenchOnly, key: IdempotencyKey
) -> SampleOut | dict[str, Any]:
    return await service.receive(claims, sample_id, key, client_info(request))


@router.post("/{sample_id}/reject", summary="Unfit sample: reject with a reason, recollect")
async def reject(
    sample_id: UUID,
    body: RejectRequest,
    request: Request,
    claims: BenchOnly,
    key: IdempotencyKey,
) -> SampleOut | dict[str, Any]:
    return await service.reject(claims, sample_id, body, key, client_info(request))
