"""Which module handles which outbox event (decision 040).

Each handler runs inside the event's lab transaction, under RLS, and must be safe to
run twice: a worker can die after the work but before the commit. Handlers call
module services only, like any other caller (ARCHITECTURE.md §2).
"""

from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.delivery import service as delivery
from app.modules.outbox.service import Event, Handler
from app.modules.statements import service as statements

# Released and amended results get their PDF here (decision 041); patient and doctor
# messages join in Stage 10.
HANDLERS: Mapping[str, tuple[Handler, ...]] = {
    "results.released": (delivery.make_report,),
    "results.amended": (delivery.make_report,),
    "micro.preliminary": (delivery.make_report,),
    "statement.requested": (statements.build,),
    # WhatsApp/SMS to the doctor, Chief Scientists and Manager join in Stage 10.
    "alerts.raised": (),
    "alerts.escalated": (),
}


async def handle(session: AsyncSession, event: Event) -> None:
    for handler in HANDLERS[event.event_type]:
        await handler(session, event)
