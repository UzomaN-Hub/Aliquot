"""Staff pages for the lab Manager (PAGES.md 27-28, FLOWS.md §2.5 and §11).

Every route is Manager-only; every write takes an Idempotency-Key (decision 027).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.core.enums import Section
from app.modules.auth.dependencies import ManagerOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.staff import service
from app.modules.staff.schemas import (
    InviteStaffRequest,
    ReasonRequest,
    StaffMemberResponse,
    StaffWithLinkResponse,
    UpdateStaffRequest,
)

router = APIRouter(prefix="/v1/staff", tags=["staff"])


@router.get("", summary="Everyone in the lab")
async def list_staff(claims: ManagerOnly) -> list[StaffMemberResponse]:
    return await service.list_staff(claims)


@router.get("/sections", summary="The sections this lab runs (what staff can be assigned to)")
async def assignable_sections(claims: ManagerOnly) -> list[Section]:
    return await service.assignable_sections(claims)


@router.get("/{user_id}", summary="One staff member")
async def get_member(user_id: UUID, claims: ManagerOnly) -> StaffMemberResponse:
    return await service.get_member(claims, user_id)


@router.post("", summary="Invite a staff member (the set-password link is shown once)")
async def invite(
    body: InviteStaffRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StaffWithLinkResponse | dict[str, Any]:
    return await service.invite(claims, body, key, client_info(request))


@router.patch("/{user_id}", summary="Change name, roles or sections")
async def update_member(
    user_id: UUID,
    body: UpdateStaffRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> StaffMemberResponse | dict[str, Any]:
    return await service.update_member(claims, user_id, body, key, client_info(request))


@router.post("/{user_id}/deactivate", summary="Someone leaves: out at once, nothing deleted")
async def deactivate(
    user_id: UUID, body: ReasonRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StaffMemberResponse | dict[str, Any]:
    return await service.deactivate(claims, user_id, body.reason, key, client_info(request))


@router.post("/{user_id}/reactivate", summary="They return: a new set-password link")
async def reactivate(
    user_id: UUID, body: ReasonRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StaffWithLinkResponse | dict[str, Any]:
    return await service.reactivate(claims, user_id, body.reason, key, client_info(request))


@router.post("/{user_id}/reset-2fa", summary="Lost phone: clear their two-step sign-in")
async def reset_two_step(
    user_id: UUID, body: ReasonRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StaffMemberResponse | dict[str, Any]:
    return await service.reset_two_step(claims, user_id, body.reason, key, client_info(request))


@router.post("/{user_id}/invite-link", summary="A new set-password link (the old one stops)")
async def new_invite_link(
    user_id: UUID, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StaffWithLinkResponse | dict[str, Any]:
    return await service.new_invite_link(claims, user_id, key, client_info(request))
