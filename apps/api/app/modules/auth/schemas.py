from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section
from app.modules.staff.service import Role

LabSlug = Field(min_length=1, max_length=40, description="The lab's address, e.g. 'demo'.")


class SignInRequest(BaseModel):
    lab: str = LabSlug
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class LabRequest(BaseModel):
    """Refresh and sign-out: the refresh token itself travels in the cookie."""

    lab: str = LabSlug


class UserResponse(BaseModel):
    id: UUID
    full_name: str
    email: str
    roles: list[Role]
    sections: list[Section]


class LabResponse(BaseModel):
    name: str
    slug: str
    timezone: str


class SessionResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  # a token kind, not a secret
    expires_in: int = Field(description="Seconds until the access token expires.")
    user: UserResponse
    lab: LabResponse


class VerifiedSessionResponse(SessionResponse):
    """The session after step 2 of two-step sign-in (decision 024)."""

    recovery_codes: list[str] | None = Field(
        default=None,
        description="Only when this code turned 2FA on: ten single-use codes, shown once.",
    )
    recovery_codes_left: int | None = Field(
        default=None, description="Only after signing in with a recovery code."
    )


class TotpSetup(BaseModel):
    secret: str = Field(description="For typing into an authenticator app by hand.")
    otpauth_uri: str
    qr_image: str = Field(description="QR code of otpauth_uri, as an SVG data: URI for <img>.")


class TwoStepResponse(BaseModel):
    """The password was right and this person needs a code: no tokens yet."""

    step: Literal["verify", "setup"]
    challenge: str = Field(description="Proof the password step passed; valid 5 minutes.")
    setup: TotpSetup | None = None


class VerifyRequest(BaseModel):
    lab: str = LabSlug
    challenge: str = Field(min_length=20, max_length=2000)
    code: str = Field(min_length=6, max_length=12)


class RecoverRequest(BaseModel):
    lab: str = LabSlug
    challenge: str = Field(min_length=20, max_length=2000)
    recovery_code: str = Field(min_length=16, max_length=40)


class LinkRequest(BaseModel):
    """Invite or reset link. The token is sent in the body, never in a URL."""

    lab: str = LabSlug
    token: str = Field(min_length=20, max_length=200)


class LinkResponse(BaseModel):
    purpose: Literal["invite", "reset"]
    full_name: str
    email: str
    lab_name: str


class SetPasswordRequest(LinkRequest):
    password: str = Field(min_length=1, max_length=1024)
