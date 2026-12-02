"""Requests (PAGES.md 15-16). Front Desk makes requests and records payment; a Manager
allows pay later; everyone signed in reads."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import CurrentUser, FrontDeskOnly, ManagerOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.requests import service
from app.modules.requests.schemas import (
    CreateRequest,
    LabelsOut,
    PayLaterRequest,
    PaymentRequest,
    RequestOut,
)

router = APIRouter(prefix="/v1/requests", tags=["requests"])


@router.post("", summary="Make a request: patient, doctor, tests, priority")
async def create(
    body: CreateRequest, request: Request, claims: FrontDeskOnly, key: IdempotencyKey
) -> RequestOut | dict[str, Any]:
    return await service.create(claims, body, key, client_info(request))


@router.get("/{request_id}", summary="One request with its tests and payment")
async def get(request_id: UUID, claims: CurrentUser) -> RequestOut:
    return await service.get(claims, request_id)


@router.get("/for-patient/{patient_id}", summary="A patient's requests, newest first")
async def for_patient(patient_id: UUID, claims: CurrentUser) -> list[RequestOut]:
    return await service.for_patient(claims, patient_id)


@router.post("/{request_id}/payment", summary="Record full payment (cash, transfer, POS)")
async def record_payment(
    request_id: UUID,
    body: PaymentRequest,
    request: Request,
    claims: FrontDeskOnly,
    key: IdempotencyKey,
) -> RequestOut | dict[str, Any]:
    return await service.record_payment(claims, request_id, body, key, client_info(request))


@router.post("/{request_id}/pay-later", summary="Allow this request to be paid later (Manager)")
async def allow_pay_later(
    request_id: UUID,
    body: PayLaterRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> RequestOut | dict[str, Any]:
    return await service.allow_pay_later(claims, request_id, body.reason, key, client_info(request))


@router.get("/{request_id}/labels", summary="The labels to print: one per container")
async def labels(request_id: UUID, claims: CurrentUser) -> LabelsOut:
    return await service.labels(claims, request_id)


@router.post("/{request_id}/labels/printed", summary="Record that the labels were printed")
async def labels_printed(
    request_id: UUID, request: Request, claims: FrontDeskOnly, key: IdempotencyKey
) -> dict[str, Any]:
    return await service.labels_printed(claims, request_id, key, client_info(request))
