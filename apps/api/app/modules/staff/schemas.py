from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section
from app.modules.staff.models import Role

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
StaffStatusName = Literal["invited", "active", "deactivated"]


class StaffMemberResponse(BaseModel):
    id: UUID
    full_name: str
    email: str
    roles: list[Role]
    sections: list[Section]
    status: StaffStatusName
    two_factor: bool = Field(description="Two-step sign-in is set up.")
    last_login_at: datetime | None
    created_at: datetime


class InviteStaffRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=254, pattern=EMAIL_PATTERN)
    roles: list[Role] = Field(min_length=1, max_length=4)
    sections: list[Section] = Field(default_factory=list, max_length=3)


class UpdateStaffRequest(BaseModel):
    """Only the fields sent change. Changing roles or sections signs them out everywhere."""

    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    roles: list[Role] | None = Field(default=None, min_length=1, max_length=4)
    sections: list[Section] | None = Field(default=None, max_length=3)


class ReasonRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500, description="Kept in the audit log.")


class StaffWithLinkResponse(BaseModel):
    """After invite, reactivate or a new invite link: the set-password link, shown once."""

    member: StaffMemberResponse
    invite_url: str | None = Field(description="Shown once; null on a replayed request.")
