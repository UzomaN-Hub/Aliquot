"""Staff: who works in a lab, with which roles and sections.

Other modules (auth) call these functions; they never touch staff tables directly.
All functions expect a lab-scoped transaction.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Section
from app.core.ids import uuid7
from app.modules.staff import repository
from app.modules.staff.models import Role as Role  # re-exported for other modules
from app.modules.staff.models import UserStatus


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
