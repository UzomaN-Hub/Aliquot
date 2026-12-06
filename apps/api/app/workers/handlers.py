"""Which module handles which outbox event (decision 040).

Each handler runs inside the event's lab transaction, under RLS, and must be safe to
run twice: a worker can die after the work but before the commit. Handlers call
module services only, like any other caller (ARCHITECTURE.md §2).
"""

from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outbox.service import Event, Handler

# Released and amended results get their PDF (Stage 9) and messages (Stage 10) here.
# Until those land the events are simply marked done.
HANDLERS: Mapping[str, tuple[Handler, ...]] = {
    "results.released": (),
    "results.amended": (),
}


async def handle(session: AsyncSession, event: Event) -> None:
    for handler in HANDLERS[event.event_type]:
        await handler(session, event)
