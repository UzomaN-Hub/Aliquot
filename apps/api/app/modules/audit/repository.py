from datetime import datetime

from sqlalchemy import func, select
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
