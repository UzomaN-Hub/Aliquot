"""Security headers on every API response (Stage 16, decision 062).

A plain ASGI middleware (not Starlette's BaseHTTPMiddleware), so streamed responses
such as live updates (SSE) pass through untouched; it only adds headers to the start
of each response. A header an endpoint sets itself (e.g. Cache-Control on public
logos) is left as it is.
"""

from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

BASE: tuple[tuple[bytes, bytes], ...] = (
    # The API returns data, never pages: nothing may run, load or frame it.
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    # Responses carry patient data: no browser or proxy keeps a copy unless the
    # endpoint says otherwise.
    (b"cache-control", b"no-store"),
)
HSTS = (b"strict-transport-security", b"max-age=63072000; includeSubDomains")


class SecurityHeaders:
    def __init__(self, app: ASGIApp, *, https: bool) -> None:
        self.app = app
        self.headers = BASE + ((HSTS,) if https else ())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def add(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend((n, v) for n, v in self.headers if n not in present)
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, add)
