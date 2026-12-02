from datetime import datetime
from uuid import UUID

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.ids import uuid7
from app.modules.auth.models import AuthSession, AuthToken, RecoveryCode, TokenPurpose

# Every query runs inside a lab-scoped transaction: RLS adds the lab filter, so a
# refresh token from another lab is simply not found.


async def add_session(session: AsyncSession, row: AuthSession) -> AuthSession:
    session.add(row)
    await session.flush()
    return row


async def get_by_token_hash(session: AsyncSession, token_hash: str) -> AuthSession | None:
    # FOR UPDATE: two refreshes with the same token are handled one after the other,
    # so the second one sees the first one's rotation (reuse detection).
    return await session.scalar(
        select(AuthSession).where(AuthSession.refresh_token_hash == token_hash).with_for_update()
    )


async def get_live_session(
    session: AsyncSession, session_id: UUID, user_id: UUID
) -> AuthSession | None:
    """Not revoked, and belongs to the person the token names. A primary-key lookup."""
    return await session.scalar(
        select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
    )


async def touch_session(session: AsyncSession, session_id: UUID, at: datetime) -> None:
    await session.execute(
        update(AuthSession).where(AuthSession.id == session_id).values(last_used_at=at)
    )


async def revoke_family(session: AsyncSession, family_id: UUID, at: datetime) -> None:
    await session.execute(
        update(AuthSession)
        .where(AuthSession.family_id == family_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=at)
    )


async def insert_token(
    session: AsyncSession,
    *,
    lab_id: UUID,
    user_id: UUID,
    purpose: TokenPurpose,
    token_hash: str,
    expires_at: datetime,
) -> None:
    # No RETURNING: the console's role may create tokens but not read them.
    await session.execute(
        insert(AuthToken).values(
            id=uuid7(),
            lab_id=lab_id,
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )


async def get_token_by_hash(session: AsyncSession, token_hash: str) -> AuthToken | None:
    return await session.scalar(
        select(AuthToken).where(AuthToken.token_hash == token_hash).with_for_update()
    )


# ── Recovery codes (decision 024) ────────────────────────────────────────
def _usable(user_id: UUID) -> tuple[ColumnElement[bool], ...]:
    """One person's codes that are neither used nor cancelled (the partial index)."""
    return (
        RecoveryCode.user_id == user_id,
        RecoveryCode.used_at.is_(None),
        RecoveryCode.revoked_at.is_(None),
    )


async def count_usable_recovery_codes(session: AsyncSession, user_id: UUID) -> int:
    return int(await session.scalar(select(func.count()).where(*_usable(user_id))) or 0)


async def revoke_recovery_codes(session: AsyncSession, user_id: UUID, at: datetime) -> None:
    await session.execute(update(RecoveryCode).where(*_usable(user_id)).values(revoked_at=at))


async def add_recovery_codes(session: AsyncSession, rows: list[RecoveryCode]) -> None:
    session.add_all(rows)
    await session.flush()


async def get_usable_recovery_code(
    session: AsyncSession, user_id: UUID, code_hash: str
) -> RecoveryCode | None:
    return await session.scalar(
        select(RecoveryCode)
        .where(RecoveryCode.code_hash == code_hash, *_usable(user_id))
        .with_for_update()
    )


# ── Ending someone's access (decision 025) ───────────────────────────────
async def revoke_user_sessions(session: AsyncSession, user_id: UUID, at: datetime) -> int:
    """Every live session of one person, on every device. Returns how many ended."""
    result = await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=at)
    )
    return int(getattr(result, "rowcount", 0) or 0)


async def expire_open_tokens(session: AsyncSession, user_id: UUID, at: datetime) -> None:
    """Unused invite and reset links stop working now (kept as a record)."""
    await session.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user_id, AuthToken.used_at.is_(None), AuthToken.expires_at > at)
        .values(expires_at=at)
    )
