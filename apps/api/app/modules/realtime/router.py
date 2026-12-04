"""Live updates (decision 036, FRONTEND.md §5): ticket through the proxy, stream direct."""

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.core.config import get_settings
from app.modules.auth.dependencies import CurrentUser
from app.modules.realtime import service

router = APIRouter(prefix="/v1/realtime", tags=["realtime"])


@router.post("/ticket", summary="A single-use, 60-second pass to open the live stream")
async def ticket(request: Request, claims: CurrentUser) -> dict[str, Any]:
    return await service.ticket(claims, str(request.base_url))


@router.get("/stream", summary="Server-Sent Events: what changed in my sections")
async def stream(ticket: str, request: Request) -> StreamingResponse:
    claims = await service.open_stream(ticket)
    return StreamingResponse(
        service.events(claims, request.is_disconnected),
        media_type="text/event-stream",
        headers={
            # The only cross-origin endpoint: the web app opens it directly.
            "Access-Control-Allow-Origin": get_settings().public_web_url,
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
