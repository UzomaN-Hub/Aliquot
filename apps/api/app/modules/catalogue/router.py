"""Test catalogue (PAGES.md 29-30). Anyone signed in reads; only a Manager changes."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import CurrentUser, ManagerOnly, client_info
from app.modules.catalogue import service
from app.modules.catalogue.schemas import (
    AddTestRequest,
    DefaultsLoaded,
    NewParameter,
    ReplaceRangesRequest,
    SpecimenOut,
    TestDetail,
    TestSummary,
    UpdateParameterRequest,
    UpdateSpecimenRequest,
    UpdateTestRequest,
)
from app.modules.idempotency.dependencies import IdempotencyKey

router = APIRouter(prefix="/v1/catalogue", tags=["catalogue"])


@router.get("/tests", summary="Every test the lab offers")
async def list_tests(claims: CurrentUser) -> list[TestSummary]:
    return await service.list_tests(claims)


@router.get("/tests/{test_id}", summary="One test with its result fields and current ranges")
async def get_test(test_id: UUID, claims: CurrentUser) -> TestDetail:
    return await service.get_test(claims, test_id)


@router.post("/defaults", summary="Copy Aliquot's default tests in (safe to repeat)")
async def load_defaults(
    request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> DefaultsLoaded | dict[str, Any]:
    return await service.load_defaults(claims, key, client_info(request))


@router.patch("/tests/{test_id}", summary="Name, price, turnaround time, on/off")
async def update_test(
    test_id: UUID,
    body: UpdateTestRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> TestDetail | dict[str, Any]:
    return await service.update_test(claims, test_id, body, key, client_info(request))


@router.patch("/specimens/{specimen_id}", summary="Rename a specimen or its container")
async def update_specimen(
    specimen_id: UUID,
    body: UpdateSpecimenRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> SpecimenOut | dict[str, Any]:
    return await service.update_specimen(claims, specimen_id, body, key, client_info(request))


@router.patch("/parameters/{parameter_id}", summary="A result field's name, unit, decimals")
async def update_parameter(
    parameter_id: UUID,
    body: UpdateParameterRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> TestDetail | dict[str, Any]:
    return await service.update_parameter(claims, parameter_id, body, key, client_info(request))


@router.put(
    "/parameters/{parameter_id}/ranges",
    summary="Replace a result field's reference ranges (the old set is retired, not deleted)",
)
async def replace_ranges(
    parameter_id: UUID,
    body: ReplaceRangesRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> TestDetail | dict[str, Any]:
    return await service.replace_ranges(claims, parameter_id, body, key, client_info(request))


@router.get("/specimens", summary="The lab's specimen types")
async def list_specimens(claims: CurrentUser) -> list[SpecimenOut]:
    return await service.list_specimens(claims)


@router.post("/tests", summary="Add a test the lab runs (any section it has switched on)")
async def add_test(
    body: AddTestRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> TestDetail | dict[str, Any]:
    return await service.add_test(claims, body, key, client_info(request))


@router.post("/tests/{test_id}/parameters", summary="Add a result field to a test")
async def add_parameter(
    test_id: UUID,
    body: NewParameter,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> TestDetail | dict[str, Any]:
    return await service.add_parameter(claims, test_id, body, key, client_info(request))
