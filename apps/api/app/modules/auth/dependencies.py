"""Request dependencies other modules use: who is calling, and CSRF protection."""

import hmac
from ipaddress import ip_address
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import AccessClaims, decode_access_token
from app.modules.auth.service import ClientInfo, require_live_session
from app.modules.staff.service import Role

_bearer = HTTPBearer(auto_error=False)


async def current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AccessClaims:
    """The signed-in user. `lab_id` comes ONLY from here (CLAUDE.md "Tenancy").

    A valid signature isn't enough: the session must still be live, the person active
    and the lab active (decision 025). Staff who leave are out on their next click."""
    if credentials is None:
        raise AppError(401, "not_signed_in", "Sign in to continue.")
    claims = decode_access_token(credentials.credentials)
    if claims is None:
        # The web app refreshes once on this code, then retries (FRONTEND.md §5).
        raise AppError(401, "token_expired", "Your sign-in has expired. Sign in again.")
    await require_live_session(claims)
    return claims


CurrentUser = Annotated[AccessClaims, Depends(current_claims)]


async def manager_only(claims: CurrentUser) -> AccessClaims:
    """Routes only a lab Manager may use (ROLES.md "Manage staff, catalogue…").
    The token's roles are current: changing someone's roles ends their sessions."""
    if Role.MANAGER not in claims.roles:
        raise AppError(403, "not_allowed", "Only a lab Manager can do this.")
    return claims


ManagerOnly = Annotated[AccessClaims, Depends(manager_only)]


async def front_desk_only(claims: CurrentUser) -> AccessClaims:
    """Registering patients and requests (ROLES.md: Front Desk only, not Managers)."""
    if Role.FRONT_DESK not in claims.roles:
        raise AppError(403, "not_allowed", "Only Front Desk staff can do this.")
    return claims


FrontDeskOnly = Annotated[AccessClaims, Depends(front_desk_only)]


async def bench_only(claims: CurrentUser) -> AccessClaims:
    """Receiving and rejecting samples (ROLES.md: Lab and Chief Scientists). The
    service then checks the sample is in one of the person's sections."""
    if not {Role.LAB_SCIENTIST, Role.CHIEF_SCIENTIST} & set(claims.roles):
        raise AppError(403, "not_allowed", "Only the section's scientists can do this.")
    return claims


BenchOnly = Annotated[AccessClaims, Depends(bench_only)]


async def chief_only(claims: CurrentUser) -> AccessClaims:
    """Verify, release and send back (ROLES.md: Chief Scientists; Lab Scientists never
    verify). The service then checks the sample is in one of their sections."""
    if Role.CHIEF_SCIENTIST not in claims.roles:
        raise AppError(403, "not_allowed", "Only a Chief Scientist can verify and release.")
    return claims


ChiefOnly = Annotated[AccessClaims, Depends(chief_only)]


async def require_csrf_header(
    x_csrf_protection: Annotated[str | None, Header()] = None,
) -> None:
    """Cookie-authenticated routes need this custom header. A cross-site form can't
    send it, and a cross-site script would need CORS, which we don't grant."""
    if x_csrf_protection != "1":
        raise AppError(
            403, "csrf_check_failed", "This request was blocked. Reload the page and try again."
        )


def _valid_ip(value: str | None) -> str | None:
    try:
        return str(ip_address(value)) if value else None
    except ValueError:
        return None


# Set by our web proxy (apps/web/src/lib/api/forward-headers.ts, decision 026).
CLIENT_IP_HEADER = "x-aliquot-client-ip"
PROXY_SECRET_HEADER = "x-aliquot-proxy-secret"  # noqa: S105  # a header name, not a secret


def client_ip(request: Request) -> str | None:
    """The visitor's IP. Behind Vercel and Render the direct connection is a proxy,
    shared by everyone, so the web proxy forwards the real IP with a shared secret.
    We believe it only when the secret matches: anyone can call the API directly and
    send any header they like. Without a match (or locally), the direct connection."""
    secret = get_settings().proxy_secret
    sent = request.headers.get(PROXY_SECRET_HEADER)
    if secret is not None and sent and hmac.compare_digest(sent, secret.get_secret_value()):
        forwarded = _valid_ip(request.headers.get(CLIENT_IP_HEADER))
        if forwarded:
            return forwarded
    return _valid_ip(request.client.host if request.client else None)


def client_info(request: Request) -> ClientInfo:
    user_agent = request.headers.get("user-agent")
    return ClientInfo(ip=client_ip(request), user_agent=user_agent[:300] if user_agent else None)
