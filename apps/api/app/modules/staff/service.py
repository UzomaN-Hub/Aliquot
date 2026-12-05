"""Staff: who works in a lab, with which roles and sections.

Other modules (auth) call these functions; they never touch staff tables directly.
All functions expect a lab-scoped transaction.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import lab_transaction
from app.core.enums import Section
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims
from app.modules.audit import service as audit
from app.modules.audit.service import ActorType
from app.modules.idempotency import service as idempotency_service
from app.modules.idempotency.service import request_hash
from app.modules.staff import repository
from app.modules.staff.models import Role as Role  # re-exported for other modules
from app.modules.staff.models import User, UserStatus
from app.modules.staff.schemas import (
    InviteStaffRequest,
    StaffMemberResponse,
    StaffStatusName,
    StaffWithLinkResponse,
    UpdateStaffRequest,
)
from app.modules.tenants import service as tenants

if TYPE_CHECKING:  # auth imports this module; at run time it's imported inside functions
    from app.modules.auth.service import ClientInfo


@dataclass(frozen=True)
class StaffAccount:
    id: UUID
    lab_id: UUID
    full_name: str
    email: str
    password_hash: str | None
    is_active: bool
    roles: tuple[Role, ...]
    sections: tuple[Section, ...]
    two_step_on: bool = False
    two_step_required: bool = False

    @property
    def needs_two_step(self) -> bool:
        """Managers and Chief Scientists always; anyone the lab requires it of; anyone
        who turned it on (ARCHITECTURE.md §9, decision 024)."""
        return (
            self.two_step_on
            or self.two_step_required
            or Role.MANAGER in self.roles
            or Role.CHIEF_SCIENTIST in self.roles
        )


async def _account(
    session: AsyncSession, user_id: UUID | None, email: str | None
) -> StaffAccount | None:
    user = (
        await repository.get_user(session, user_id)
        if user_id is not None
        else await repository.get_user_by_email(session, email or "")
    )
    if user is None:
        return None
    return StaffAccount(
        id=user.id,
        lab_id=user.lab_id,
        full_name=user.full_name,
        email=user.email,
        password_hash=user.password_hash,
        is_active=user.status is UserStatus.ACTIVE,
        roles=tuple(await repository.get_roles(session, user.id)),
        sections=tuple(await repository.get_sections(session, user.id)),
        two_step_on=user.totp_secret_enc is not None,
        two_step_required=user.totp_required,
    )


async def find_account_by_email(session: AsyncSession, email: str) -> StaffAccount | None:
    return await _account(session, None, normalise_email(email))


async def get_account(session: AsyncSession, user_id: UUID) -> StaffAccount | None:
    return await _account(session, user_id, None)


async def record_sign_in(
    session: AsyncSession, user_id: UUID, at: datetime, new_password_hash: str | None = None
) -> None:
    await repository.set_signed_in(session, user_id, at, new_password_hash)


def normalise_email(email: str) -> str:
    return email.strip().lower()


async def create_first_manager(
    session: AsyncSession, *, lab_id: UUID, full_name: str, email: str
) -> UUID:
    """A new lab's first Manager, status invited (no password until they set one).
    Called by the console inside its platform transaction."""
    user_id = uuid7()
    await repository.insert_user(
        session,
        user_id=user_id,
        lab_id=lab_id,
        full_name=full_name.strip(),
        email=normalise_email(email),
        roles=[Role.MANAGER],
    )
    return user_id


async def activate(session: AsyncSession, user_id: UUID, password_hash: str) -> None:
    """Set the first password from an invite (or a new one from a reset) and activate."""
    await repository.activate_with_password(session, user_id, password_hash)


# ── Two-step sign-in state (decision 024). The rules live in auth; this module
# only keeps the columns, so auth never touches the users table itself. ──────
@dataclass(frozen=True)
class TwoStepState:
    is_active: bool
    secret_enc: str | None
    last_step: int | None
    failed_attempts: int
    locked_until: datetime | None


async def lock_two_step(session: AsyncSession, user_id: UUID) -> TwoStepState | None:
    """Read and lock the person's row for the rest of the transaction."""
    user = await repository.lock_user(session, user_id)
    if user is None:
        return None
    return TwoStepState(
        is_active=user.status is UserStatus.ACTIVE,
        secret_enc=user.totp_secret_enc,
        last_step=user.totp_last_step,
        failed_attempts=user.totp_failed_attempts,
        locked_until=user.totp_locked_until,
    )


async def record_two_step_failure(
    session: AsyncSession, user_id: UUID, *, failed_attempts: int, locked_until: datetime | None
) -> None:
    await repository.update_user(
        session,
        user_id,
        {"totp_failed_attempts": failed_attempts, "totp_locked_until": locked_until},
    )


async def record_two_step_success(
    session: AsyncSession,
    user_id: UUID,
    *,
    at: datetime,
    step: int | None,
    new_secret_enc: str | None = None,
) -> None:
    """A good code (or recovery code, step None): clear the lock, remember the step,
    and save the secret when this code confirmed a new phone."""
    values: dict[str, object] = {
        "totp_failed_attempts": 0,
        "totp_locked_until": None,
        "last_login_at": at,
    }
    if step is not None:
        values["totp_last_step"] = step
    if new_secret_enc is not None:
        values["totp_secret_enc"] = new_secret_enc
    await repository.update_user(session, user_id, values)


async def update_password_hash(session: AsyncSession, user_id: UUID, password_hash: str) -> None:
    """A stronger hash of the same password, made when the hashing cost was raised."""
    await repository.update_user(session, user_id, {"password_hash": password_hash})


async def is_active(session: AsyncSession, user_id: UUID) -> bool:
    """Deactivated staff stop on their very next request, not when a token runs out."""
    user = await repository.get_user(session, user_id)
    return user is not None and user.status is UserStatus.ACTIVE


# ── Staff management: the Manager's Staff pages (PAGES 27-28, FLOWS §2.5, §11) ──
# Signing out, links and recovery codes belong to `auth`, and auth already imports this
# module, so auth is imported inside the functions below. A top-level import would make
# the two modules import each other while still half-loaded.
def staff_not_found() -> AppError:
    return AppError(404, "staff_not_found", "We couldn't find that staff member.")


def not_on_yourself() -> AppError:
    return AppError(
        409, "not_on_yourself", "You can't do this to your own account. Ask another Manager."
    )


def last_manager() -> AppError:
    return AppError(
        409,
        "last_manager",
        "The lab needs at least one active Manager. Make someone else a Manager first.",
    )


def email_taken() -> AppError:
    return AppError(409, "email_taken", "Someone in this lab already uses that email.", "email")


_SECTION_ROLES = {Role.CHIEF_SCIENTIST, Role.LAB_SCIENTIST}


def _check_assignment(
    roles: list[Role], sections: list[Section], enabled: list[Section]
) -> tuple[list[Role], list[Section]]:
    """Roles and sections that make sense together (ROLES.md). Sorted, no repeats."""
    roles = sorted(set(roles))
    sections = sorted(set(sections))
    needs_sections = bool(_SECTION_ROLES & set(roles))
    if needs_sections and not sections:
        raise AppError(
            422,
            "sections_required",
            "Chief Scientists and Lab Scientists need at least one section.",
            "sections",
        )
    if sections and not needs_sections:
        raise AppError(
            422,
            "sections_not_used",
            "Only Chief Scientists and Lab Scientists work in sections.",
            "sections",
        )
    off = [section for section in sections if section not in enabled]
    if off:
        raise AppError(
            422, "section_off", "That section isn't switched on for this lab.", "sections"
        )
    return roles, sections


def _status(user: User) -> StaffStatusName:
    return user.status.value


async def _member(session: AsyncSession, user_id: UUID) -> StaffMemberResponse:
    user = await repository.get_user(session, user_id)
    if user is None:
        raise staff_not_found()
    await session.refresh(user)  # see the changes made by UPDATE statements in this transaction
    return StaffMemberResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        roles=await repository.get_roles(session, user.id),
        sections=await repository.get_sections(session, user.id),
        status=_status(user),
        two_factor=user.totp_secret_enc is not None,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


async def _target(session: AsyncSession, user_id: UUID) -> User:
    user = await repository.lock_user(session, user_id)
    if user is None:
        raise staff_not_found()
    return user


async def _invite_link(session: AsyncSession, claims: AccessClaims, user_id: UUID) -> str:
    from app.modules.auth import service as auth  # see the note above

    await auth.cancel_ways_in(session, user_id)  # any older link stops working
    slug = await tenants.lab_slug(session, claims.lab_id)
    return await auth.create_invite(session, lab_id=claims.lab_id, lab_slug=slug, user_id=user_id)


async def _audit(
    session: AsyncSession,
    claims: AccessClaims,
    client: "ClientInfo",
    action: str,
    user_id: UUID,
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
        entity="user",
        entity_id=user_id,
        before=before,
        after=after,
        ip=client.ip,
    )


def _without_link(response: StaffWithLinkResponse) -> dict[str, Any]:
    # A replayed request gets everything but the link: the raw token exists only once.
    return response.model_copy(update={"invite_url": None}).model_dump(mode="json")


async def list_staff(claims: AccessClaims) -> list[StaffMemberResponse]:
    async with lab_transaction(claims.lab_id) as session:
        users = await repository.list_users(session)
        roles = await repository.roles_by_user(session)
        sections = await repository.sections_by_user(session)
    return [
        StaffMemberResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            roles=roles.get(user.id, []),
            sections=sections.get(user.id, []),
            status=_status(user),
            two_factor=user.totp_secret_enc is not None,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )
        for user in users
    ]


async def assignable_sections(claims: AccessClaims) -> list[Section]:
    async with lab_transaction(claims.lab_id) as session:
        return await tenants.enabled_sections(session, claims.lab_id)


async def get_member(claims: AccessClaims, user_id: UUID) -> StaffMemberResponse:
    async with lab_transaction(claims.lab_id) as session:
        return await _member(session, user_id)


async def invite(
    claims: AccessClaims, body: InviteStaffRequest, key: str | None, client: "ClientInfo"
) -> StaffWithLinkResponse | dict[str, Any]:
    """A new staff member, status invited, with a 72-hour set-password link shown once
    (email arrives later). Their first sign-in sets up 2FA if their role needs it."""
    email = normalise_email(body.email)
    full_name = body.full_name.strip()

    async def action() -> StaffWithLinkResponse:
        roles, sections = _check_assignment(
            body.roles, body.sections, await tenants.enabled_sections(session, claims.lab_id)
        )
        if await repository.get_user_by_email(session, email) is not None:
            raise email_taken()
        user_id = uuid7()
        await repository.add_user(
            session,
            user_id=user_id,
            lab_id=claims.lab_id,
            full_name=full_name,
            email=email,
            created_by=claims.user_id,
        )
        await repository.replace_roles(session, claims.lab_id, user_id, roles)
        await repository.replace_sections(session, claims.lab_id, user_id, sections)
        url = await _invite_link(session, claims, user_id)
        await _audit(
            session,
            claims,
            client,
            "staff.invited",
            user_id,
            after={"full_name": full_name, "email": email, "roles": roles, "sections": sections},
        )
        return StaffWithLinkResponse(member=await _member(session, user_id), invite_url=url)

    fingerprint = request_hash(["invite", email, full_name, body.roles, body.sections])
    async with lab_transaction(claims.lab_id) as session:
        try:
            return await idempotency_service.run_once(
                session, claims, key, fingerprint, action, stored_copy=_without_link
            )
        except IntegrityError as error:  # two invites for one email at the same moment
            raise email_taken() from error


async def update_member(
    claims: AccessClaims,
    user_id: UUID,
    body: UpdateStaffRequest,
    key: str | None,
    client: "ClientInfo",
) -> StaffMemberResponse | dict[str, Any]:
    """Name, roles, sections. New roles or sections sign them out everywhere, so the new
    permissions apply on their next request (ARCHITECTURE.md §9)."""
    from app.modules.auth import service as auth  # see the note above

    async def action() -> StaffMemberResponse:
        user = await _target(session, user_id)
        managers = await repository.lock_active_managers(session)
        old_roles = await repository.get_roles(session, user_id)
        old_sections = await repository.get_sections(session, user_id)
        roles, sections = _check_assignment(
            body.roles if body.roles is not None else old_roles,
            body.sections if body.sections is not None else old_sections,
            await tenants.enabled_sections(session, claims.lab_id),
        )
        if managers == [user_id] and Role.MANAGER not in roles:
            raise last_manager()
        before: dict[str, Any] = {}
        after: dict[str, Any] = {}
        if body.full_name is not None and body.full_name.strip() != user.full_name:
            before["full_name"], after["full_name"] = user.full_name, body.full_name.strip()
            await repository.update_user(
                session, user_id, {"full_name": after["full_name"], "updated_by": claims.user_id}
            )
        if roles != sorted(old_roles):
            before["roles"], after["roles"] = sorted(old_roles), roles
            await repository.replace_roles(session, claims.lab_id, user_id, roles)
        if sections != sorted(old_sections):
            before["sections"], after["sections"] = sorted(old_sections), sections
            await repository.replace_sections(session, claims.lab_id, user_id, sections)
        if "roles" in after or "sections" in after:
            after["sessions_ended"] = await auth.end_all_sessions(session, user_id)
        if after:
            await _audit(
                session, claims, client, "staff.updated", user_id, before=before, after=after
            )
        return await _member(session, user_id)

    fingerprint = request_hash(["update", str(user_id), body.model_dump(mode="json")])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency_service.run_once(session, claims, key, fingerprint, action)


async def deactivate(
    claims: AccessClaims, user_id: UUID, reason: str, key: str | None, client: "ClientInfo"
) -> StaffMemberResponse | dict[str, Any]:
    """Someone leaves (FLOWS.md §11): every session ends, unused links and recovery
    codes stop working, nothing is deleted. Never yourself or the last Manager."""
    from app.modules.auth import service as auth  # see the note above

    if user_id == claims.user_id:
        raise not_on_yourself()

    async def action() -> StaffMemberResponse:
        managers = await repository.lock_active_managers(session)
        user = await _target(session, user_id)
        if user.status is not UserStatus.DEACTIVATED:
            if managers == [user_id]:
                raise last_manager()  # pragma: no cover: the Manager asking is active too
            await repository.update_user(
                session,
                user_id,
                {"status": UserStatus.DEACTIVATED, "updated_by": claims.user_id},
            )
            ended = await auth.end_all_sessions(session, user_id)
            await auth.cancel_ways_in(session, user_id)
            await _audit(
                session,
                claims,
                client,
                "staff.deactivated",
                user_id,
                after={"reason": reason.strip(), "sessions_ended": ended},
            )
        return await _member(session, user_id)

    fingerprint = request_hash(["deactivate", str(user_id), reason])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency_service.run_once(session, claims, key, fingerprint, action)


async def reactivate(
    claims: AccessClaims, user_id: UUID, reason: str, key: str | None, client: "ClientInfo"
) -> StaffWithLinkResponse | dict[str, Any]:
    """They come back: a fresh start. A new set-password link (shown once); the old
    password, 2FA and recovery codes don't come back (FLOWS.md §11)."""

    async def action() -> StaffWithLinkResponse:
        user = await _target(session, user_id)
        if user.status is not UserStatus.DEACTIVATED:
            raise AppError(409, "not_deactivated", "Only a deactivated staff member can return.")
        await repository.update_user(
            session,
            user_id,
            {
                "status": UserStatus.INVITED,
                "password_hash": None,
                "totp_secret_enc": None,
                "totp_last_step": None,
                "totp_failed_attempts": 0,
                "totp_locked_until": None,
                "updated_by": claims.user_id,
            },
        )
        url = await _invite_link(session, claims, user_id)
        await _audit(
            session, claims, client, "staff.reactivated", user_id, after={"reason": reason.strip()}
        )
        return StaffWithLinkResponse(member=await _member(session, user_id), invite_url=url)

    fingerprint = request_hash(["reactivate", str(user_id), reason])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency_service.run_once(
            session, claims, key, fingerprint, action, stored_copy=_without_link
        )


async def reset_two_step(
    claims: AccessClaims, user_id: UUID, reason: str, key: str | None, client: "ClientInfo"
) -> StaffMemberResponse | dict[str, Any]:
    """A lost phone: their 2FA and recovery codes are cleared and every session ends.
    Their next sign-in asks for their password, then shows a new QR code."""
    from app.modules.auth import service as auth  # see the note above

    if user_id == claims.user_id:
        raise not_on_yourself()

    async def action() -> StaffMemberResponse:
        user = await _target(session, user_id)
        if user.status is not UserStatus.ACTIVE:
            raise AppError(409, "not_active", "Only an active staff member's 2FA can be reset.")
        await repository.update_user(
            session,
            user_id,
            {
                "totp_secret_enc": None,
                "totp_last_step": None,
                "totp_failed_attempts": 0,
                "totp_locked_until": None,
                "updated_by": claims.user_id,
            },
        )
        ended = await auth.end_all_sessions(session, user_id)
        await auth.cancel_ways_in(session, user_id)
        await _audit(
            session,
            claims,
            client,
            "staff.2fa_reset",
            user_id,
            after={"reason": reason.strip(), "sessions_ended": ended},
        )
        return await _member(session, user_id)

    fingerprint = request_hash(["reset2fa", str(user_id), reason])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency_service.run_once(session, claims, key, fingerprint, action)


async def new_invite_link(
    claims: AccessClaims, user_id: UUID, key: str | None, client: "ClientInfo"
) -> StaffWithLinkResponse | dict[str, Any]:
    """A fresh 72-hour link for someone who hasn't set a password yet; the old one stops."""

    async def action() -> StaffWithLinkResponse:
        user = await _target(session, user_id)
        if user.status is not UserStatus.INVITED:
            raise AppError(409, "not_invited", "They've already set a password.")
        url = await _invite_link(session, claims, user_id)
        await _audit(session, claims, client, "staff.invite_resent", user_id)
        return StaffWithLinkResponse(member=await _member(session, user_id), invite_url=url)

    fingerprint = request_hash(["invite_link", str(user_id)])
    async with lab_transaction(claims.lab_id) as session:
        return await idempotency_service.run_once(
            session, claims, key, fingerprint, action, stored_copy=_without_link
        )


async def names(session: AsyncSession, user_ids: list[UUID]) -> dict[UUID, str]:
    """Full names by id, inside the caller's transaction (who entered, who verified)."""
    return await repository.names(session, list(set(user_ids)))
