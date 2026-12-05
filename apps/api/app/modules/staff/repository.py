from datetime import datetime
from uuid import UUID

from sqlalchemy import case, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Section
from app.modules.staff.models import Role, User, UserRole, UserSection, UserStatus

# Every query here runs inside a lab-scoped transaction: RLS adds the lab filter.


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == email))


async def get_user(session: AsyncSession, user_id: UUID) -> User | None:
    return await session.get(User, user_id)


async def get_roles(session: AsyncSession, user_id: UUID) -> list[Role]:
    rows = await session.scalars(
        select(UserRole.role).where(UserRole.user_id == user_id).order_by(UserRole.role)
    )
    return list(rows)


async def get_sections(session: AsyncSession, user_id: UUID) -> list[Section]:
    rows = await session.scalars(
        select(UserSection.section)
        .where(UserSection.user_id == user_id)
        .order_by(UserSection.section)
    )
    return list(rows)


async def set_signed_in(
    session: AsyncSession, user_id: UUID, at: datetime, new_password_hash: str | None
) -> None:
    values: dict[str, object] = {"last_login_at": at}
    if new_password_hash is not None:
        values["password_hash"] = new_password_hash
    await session.execute(update(User).where(User.id == user_id).values(**values))


async def insert_user(
    session: AsyncSession,
    *,
    user_id: UUID,
    lab_id: UUID,
    full_name: str,
    email: str,
    roles: list[Role],
) -> None:
    """Plain INSERTs without RETURNING: the platform role may create staff but never
    read them back (decision 015)."""
    await session.execute(
        insert(User).values(
            id=user_id,
            lab_id=lab_id,
            full_name=full_name,
            email=email,
            status=UserStatus.INVITED,
        )
    )
    for role in roles:
        await session.execute(insert(UserRole).values(lab_id=lab_id, user_id=user_id, role=role))


async def activate_with_password(session: AsyncSession, user_id: UUID, password_hash: str) -> None:
    await session.execute(
        update(User)
        .where(User.id == user_id)
        .values(password_hash=password_hash, status=UserStatus.ACTIVE)
    )


async def lock_user(session: AsyncSession, user_id: UUID) -> User | None:
    """The row, locked until commit: two code checks for one person run one at a time,
    so the try counter and the used time step can't race."""
    return await session.scalar(select(User).where(User.id == user_id).with_for_update())


async def update_user(session: AsyncSession, user_id: UUID, values: dict[str, object]) -> None:
    await session.execute(update(User).where(User.id == user_id).values(**values))


# ── Staff management (Manager, FLOWS.md §11) ─────────────────────────────
async def list_users(session: AsyncSession) -> list[User]:
    """Everyone in the lab: active first, then invited, then deactivated, by name."""
    status_order = case(
        (User.status == UserStatus.ACTIVE, 0), (User.status == UserStatus.INVITED, 1), else_=2
    )
    rows = await session.scalars(select(User).order_by(status_order, User.full_name, User.email))
    return list(rows)


async def roles_by_user(session: AsyncSession) -> dict[UUID, list[Role]]:
    """Every person's roles in one query (no query per person)."""
    found: dict[UUID, list[Role]] = {}
    for user_id, role in await session.execute(
        select(UserRole.user_id, UserRole.role).order_by(UserRole.role)
    ):
        found.setdefault(user_id, []).append(role)
    return found


async def sections_by_user(session: AsyncSession) -> dict[UUID, list[Section]]:
    found: dict[UUID, list[Section]] = {}
    for user_id, section in await session.execute(
        select(UserSection.user_id, UserSection.section).order_by(UserSection.section)
    ):
        found.setdefault(user_id, []).append(section)
    return found


async def add_user(
    session: AsyncSession,
    *,
    user_id: UUID,
    lab_id: UUID,
    full_name: str,
    email: str,
    created_by: UUID,
) -> None:
    await session.execute(
        insert(User).values(
            id=user_id,
            lab_id=lab_id,
            full_name=full_name,
            email=email,
            status=UserStatus.INVITED,
            created_by=created_by,
            updated_by=created_by,
        )
    )


async def replace_roles(
    session: AsyncSession, lab_id: UUID, user_id: UUID, roles: list[Role]
) -> None:
    await session.execute(delete(UserRole).where(UserRole.user_id == user_id))
    for role in roles:
        await session.execute(insert(UserRole).values(lab_id=lab_id, user_id=user_id, role=role))


async def replace_sections(
    session: AsyncSession, lab_id: UUID, user_id: UUID, sections: list[Section]
) -> None:
    await session.execute(delete(UserSection).where(UserSection.user_id == user_id))
    for section in sections:
        await session.execute(
            insert(UserSection).values(lab_id=lab_id, user_id=user_id, section=section)
        )


async def lock_active_managers(session: AsyncSession) -> list[UUID]:
    """Active Managers, locked until commit: two Managers deactivating each other at
    the same moment can't leave the lab with none."""
    rows = await session.scalars(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .where(UserRole.role == Role.MANAGER, User.status == UserStatus.ACTIVE)
        .order_by(User.id)
        .with_for_update(of=User)
    )
    return list(rows)


async def names(session: AsyncSession, user_ids: list[UUID]) -> dict[UUID, str]:
    if not user_ids:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))
    return {user_id: name for user_id, name in rows}
