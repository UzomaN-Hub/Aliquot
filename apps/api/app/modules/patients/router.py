"""Patients (PAGES.md 12-14). Anyone signed in reads; only Front Desk registers or edits.

Search is a POST: names and phones are patient data and never go in a URL, where
they would land in browser history, proxies and access logs (CLAUDE.md).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.auth.dependencies import CurrentUser, FrontDeskOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.patients import service
from app.modules.patients.schemas import (
    AddDoctorRequest,
    DoctorOut,
    DoctorSearchRequest,
    DuplicateCheckRequest,
    PatientOut,
    RegisterRequest,
    SearchRequest,
    UpdatePatientRequest,
)

router = APIRouter(prefix="/v1/patients", tags=["patients"])


@router.post("/search", summary="Find patients by name, phone or hospital number")
async def search(body: SearchRequest, claims: CurrentUser) -> list[PatientOut]:
    return await service.search(claims, body.query)


@router.get("/recent", summary="The patients most recently registered or updated")
async def recent(claims: CurrentUser) -> list[PatientOut]:
    return await service.recent(claims)


@router.post("/duplicates", summary="Patients who may be this person (before registering)")
async def duplicates(body: DuplicateCheckRequest, claims: FrontDeskOnly) -> list[PatientOut]:
    return await service.duplicates(claims, body)


@router.post("", summary="Register a patient")
async def register(
    body: RegisterRequest, request: Request, claims: FrontDeskOnly, key: IdempotencyKey
) -> PatientOut | dict[str, Any]:
    return await service.register(claims, body, key, client_info(request))


@router.get("/{patient_id}", summary="One patient")
async def get(patient_id: UUID, claims: CurrentUser) -> PatientOut:
    return await service.get(claims, patient_id)


@router.patch("/{patient_id}", summary="Correct a patient's details")
async def update(
    patient_id: UUID,
    body: UpdatePatientRequest,
    request: Request,
    claims: FrontDeskOnly,
    key: IdempotencyKey,
) -> PatientOut | dict[str, Any]:
    return await service.update(claims, patient_id, body, key, client_info(request))


doctors_router = APIRouter(prefix="/v1/doctors", tags=["doctors"])


@doctors_router.post("/search", summary="Find a referring doctor by name or facility")
async def search_doctors(body: DoctorSearchRequest, claims: CurrentUser) -> list[DoctorOut]:
    return await service.search_doctors(claims, body.query)


@doctors_router.post("", summary="Add a referring doctor (the same phone returns the same doctor)")
async def add_doctor(
    body: AddDoctorRequest, request: Request, claims: FrontDeskOnly, key: IdempotencyKey
) -> DoctorOut | dict[str, Any]:
    return await service.add_doctor(claims, body, key, client_info(request))
