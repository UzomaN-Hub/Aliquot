from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditEntry

# Runs inside a lab-scoped transaction: RLS limits it to that lab's entries.


async def count_since(
    session: AsyncSession,
    *,
    action: str,
    ip: str | None,
    since: datetime,
    email: str | None = None,
) -> int:
    """How many `action` entries from this IP (and, if given, for this email) since
    `since`. Served by audit_log_sign_in_failed_idx (lab_id, ip, at)."""
    query = select(func.count()).where(
        AuditEntry.action == action,
        # `=` / IS NULL, not IS NOT DISTINCT FROM: only these can use the index on ip.
        AuditEntry.ip == ip if ip is not None else AuditEntry.ip.is_(None),
        AuditEntry.at >= since,
    )
    if email is not None:
        query = query.where(AuditEntry.after["email"].astext == email)
    return int(await session.scalar(query) or 0)


async def page(
    session: AsyncSession,
    *,
    prefixes: tuple[str, ...],
    entity: str | None,
    entity_id: UUID | None,
    actor_id: UUID | None,
    since: datetime | None,
    until: datetime | None,
    after: tuple[datetime, UUID] | None,
    limit: int,
) -> list[AuditEntry]:
    """Newest first, one page at a time. `after` is the last row of the previous page
    (keyset paging: no OFFSET, so page 500 costs the same as page 1)."""
    query = select(AuditEntry).order_by(AuditEntry.at.desc(), AuditEntry.id.desc()).limit(limit)
    if prefixes:
        query = query.where(or_(*(AuditEntry.action.startswith(p) for p in prefixes)))
    if entity is not None:
        query = query.where(AuditEntry.entity == entity)
    if entity_id is not None:
        query = query.where(AuditEntry.entity_id == entity_id)
    if actor_id is not None:
        query = query.where(AuditEntry.actor_id == actor_id)
    if since is not None:
        query = query.where(AuditEntry.at >= since)
    if until is not None:
        query = query.where(AuditEntry.at < until)
    if after is not None:
        query = query.where(tuple_(AuditEntry.at, AuditEntry.id) < tuple_(*after))
    return list(await session.scalars(query))
