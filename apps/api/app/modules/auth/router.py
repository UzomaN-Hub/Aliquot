from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import get_settings
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser, client_info, require_csrf_header
from app.modules.auth.schemas import (
    LabRequest,
    LabResponse,
    LinkRequest,
    LinkResponse,
    RecoverRequest,
    SessionResponse,
    SetPasswordRequest,
    SignInRequest,
    TotpSetup,
    TwoStepResponse,
    UserResponse,
    VerifiedSessionResponse,
    VerifyRequest,
)
from app.modules.staff.service import StaffAccount

router = APIRouter(prefix="/v1/auth", tags=["auth"])

# The browser reaches us through the web's same-origin proxy at /api/v1/auth
# (decision 003), so that is the cookie's path, not our own /v1/auth.
COOKIE_PATH = "/api/v1/auth"


def _secure() -> bool:
    # Local dev is plain http://localhost, where Safari (and older Firefox) drop
    # Secure cookies. Every deployed environment is HTTPS and keeps Secure.
    return get_settings().environment != "local"


def cookie_name(lab_slug: str) -> str:
    # One cookie per lab, so staff of two labs can be signed in to both.
    # `__Secure-` makes browsers refuse the cookie unless it is Secure.
    prefix = "__Secure-" if _secure() else ""
    return f"{prefix}refresh-{lab_slug}"


def _user(account: StaffAccount) -> UserResponse:
    return UserResponse(
        id=account.id,
        full_name=account.full_name,
        email=account.email,
        roles=list(account.roles),
        sections=list(account.sections),
    )


def _respond(signed_in: service.SignedIn, response: Response) -> SessionResponse:
    # No max_age or expires: a browser-session cookie, gone when the browser closes
    # (decision 030). The server still ends the session after 7 days or 15 idle minutes.
    response.set_cookie(
        cookie_name(signed_in.lab.slug),
        signed_in.refresh_token,
        path=COOKIE_PATH,
        secure=_secure(),
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return SessionResponse(
        access_token=signed_in.access_token,
        expires_in=signed_in.expires_in_seconds,
        user=_user(signed_in.account),
        lab=LabResponse(
            name=signed_in.lab.name, slug=signed_in.lab.slug, timezone=signed_in.lab.timezone
        ),
    )


@router.post("/sign-in", summary="Sign in with email and password")
async def sign_in(
    body: SignInRequest, request: Request, response: Response
) -> SessionResponse | TwoStepResponse:
    """Returns a 15-minute access token and sets the refresh cookie for this lab, or,
    for staff who need two-step sign-in, a challenge for `/verify` and no tokens.

    Not idempotency-keyed on purpose (nor are verify and recover): a replayed sign-in
    must not hand out stored tokens, and a code can't be used twice anyway.
    """
    result = await service.sign_in(body.lab, body.email, body.password, client_info(request))
    if isinstance(result, service.TwoStep):
        response.headers["Cache-Control"] = "no-store"  # may carry a new secret
        setup = result.setup
        return TwoStepResponse(
            step=result.step,
            challenge=result.challenge,
            setup=TotpSetup(
                secret=setup.secret, otpauth_uri=setup.otpauth_uri, qr_image=setup.qr_image
            )
            if setup
            else None,
        )
    return _respond(result, response)


def _verified(signed_in: service.SignedIn, response: Response) -> VerifiedSessionResponse:
    return VerifiedSessionResponse(
        **_respond(signed_in, response).model_dump(),
        recovery_codes=list(signed_in.recovery_codes) if signed_in.recovery_codes else None,
        recovery_codes_left=signed_in.recovery_codes_left,
    )


@router.post("/verify", summary="Two-step sign-in, step 2: the 6-digit code")
async def verify(
    body: VerifyRequest, request: Request, response: Response
) -> VerifiedSessionResponse:
    """The first time, this also turns two-step sign-in on and returns ten recovery
    codes, shown once."""
    signed_in = await service.verify(body.lab, body.challenge, body.code, client_info(request))
    return _verified(signed_in, response)


@router.post("/recover", summary="Step 2 without the phone: a single-use recovery code")
async def recover(
    body: RecoverRequest, request: Request, response: Response
) -> VerifiedSessionResponse:
    signed_in = await service.verify_recovery(
        body.lab, body.challenge, body.recovery_code, client_info(request)
    )
    return _verified(signed_in, response)


@router.post(
    "/refresh",
    summary="Swap the refresh cookie for a new token pair",
    dependencies=[Depends(require_csrf_header)],
)
async def refresh(body: LabRequest, request: Request, response: Response) -> SessionResponse:
    token = request.cookies.get(cookie_name(body.lab))
    if not token:
        raise service.session_ended()
    signed_in = await service.refresh(body.lab, token, client_info(request))
    return _respond(signed_in, response)


@router.post(
    "/sign-out",
    summary="End this device's session",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf_header)],
)
async def sign_out(
    body: LabRequest,
    request: Request,
    response: Response,
) -> None:
    await service.sign_out(
        body.lab, request.cookies.get(cookie_name(body.lab)), client_info(request)
    )
    response.delete_cookie(
        cookie_name(body.lab), path=COOKIE_PATH, secure=_secure(), httponly=True, samesite="lax"
    )


@router.get("/me", summary="The signed-in user")
async def me(claims: CurrentUser) -> UserResponse:
    return _user(await service.get_me(claims))


@router.post("/link", summary="Who an invite or reset link is for")
async def check_link(body: LinkRequest) -> LinkResponse:
    """Lets the set-password page greet the person by name before they choose a password."""
    info = await service.check_link(body.lab, body.token)
    return LinkResponse(
        purpose=info.purpose.value,
        full_name=info.full_name,
        email=info.email,
        lab_name=info.lab_name,
    )


@router.post(
    "/set-password",
    summary="Choose a password from an invite or reset link",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def set_password(body: SetPasswordRequest, request: Request) -> None:
    await service.set_password(body.lab, body.token, body.password, client_info(request))
