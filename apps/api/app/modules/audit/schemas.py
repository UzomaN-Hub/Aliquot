from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Area = Literal["results", "samples", "front_desk", "staff", "catalogue", "statements"]


class AuditQuery(BaseModel):
    """Filters for the audit log screen. None of them is patient data: an area, dates,
    a staff member, or a sample barcode (a lab number, not a person)."""

    area: Area | None = None
    date_from: date | None = None
    date_to: date | None = None
    person: UUID | None = None
    barcode: str | None = Field(default=None, max_length=30, pattern=r"^[0-9A-Za-z-]+$")
    cursor: str | None = Field(default=None, max_length=100)


class AuditItem(BaseModel):
    id: UUID
    at: datetime
    who: str
    action: str
    what: str = Field(description="What happened, in plain words.")
    entity: str
    item: str | None = Field(description="Sample barcode or staff name, when there is one.")
    details: list[str] = Field(
        description="What changed, in plain sentences (decision 052). Never ids or raw data."
    )
    ip: str | None


class AuditPage(BaseModel):
    items: list[AuditItem]
    next_cursor: str | None
