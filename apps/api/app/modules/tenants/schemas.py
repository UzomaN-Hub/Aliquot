from typing import Literal

from pydantic import BaseModel, Field

from app.core.enums import LabStatus


class LabBrandingResponse(BaseModel):
    """Public: shown on the sign-in page and the 'Unavailable' page."""

    name: str
    slug: str
    status: LabStatus
    logo_version: str | None = None


# ── The Manager's own lab settings (PAGES 32, decision 046) ──────────────
class Signatory(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    title: str = Field(
        min_length=2, max_length=120, description="e.g. Consultant Chemical Pathologist"
    )


class LabSettingsOut(BaseModel):
    name: str = Field(description="Set by the platform; read-only here.")
    slug: str
    timezone: str
    legal_name: str | None
    address: str | None
    phone: str | None
    email: str | None
    has_logo: bool
    logo_version: str | None = Field(description="Changes when the logo changes (for caching).")
    signatories: list[Signatory]
    link_expiry_hours: int
    escalation_minutes: int


class LabSettingsUpdate(BaseModel):
    """Only the fields sent are changed. An empty string clears a contact field."""

    legal_name: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=200)
    signatories: list[Signatory] | None = Field(default=None, max_length=3)
    link_expiry_hours: int | None = Field(default=None, ge=1, le=168)
    escalation_minutes: int | None = Field(default=None, ge=5, le=120)


# ── The lab's public landing page (decision 055) ─────────────────────────
LandingTemplate = Literal["classic", "split", "simple"]


class LandingContent(BaseModel):
    """What the Manager writes. Plain text only: shown as text, never as HTML."""

    template: LandingTemplate = "classic"
    statement: str | None = Field(
        default=None, max_length=160, description="One line under the lab's name."
    )
    about: str | None = Field(default=None, max_length=1200)
    mission: str | None = Field(default=None, max_length=400)
    vision: str | None = Field(default=None, max_length=400)


class LandingOut(LandingContent):
    """The Manager's view in Settings."""

    slug: str
    background_version: str | None = Field(description="Changes when the image changes.")


class PublicLanding(LandingContent):
    """Anyone may see this: the lab's public page, before sign-in."""

    name: str
    slug: str
    status: LabStatus
    logo_version: str | None
    background_version: str | None
    address: str | None
    phone: str | None
    email: str | None
