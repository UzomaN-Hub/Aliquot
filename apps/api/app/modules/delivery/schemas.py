from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ReportOut(BaseModel):
    id: UUID
    version: int
    kind: Literal["preliminary", "final", "amended"]
    generated_at: datetime


class SampleReports(BaseModel):
    """A sample's PDFs, newest first. `pending`: one is being made; `failed`: making it
    failed after every retry and needs a look."""

    items: list[ReportOut]
    pending: bool
    failed: bool


# ── Patient result links (decision 043) ──────────────────────────────────
class PatientLinkOut(BaseModel):
    """The only time the link exists in full: it isn't stored, so copy it now."""

    url: str
    expires_at: datetime
    phone: str | None = Field(
        default=None, description="The patient's number with country code, for WhatsApp."
    )
    message: str = Field(
        default="", description="Ready to send from the lab's own WhatsApp (decision 061)."
    )


class LinkIn(BaseModel):
    token: str = Field(min_length=20, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")


class LinkOpenIn(LinkIn):
    digits: str = Field(pattern=r"^[0-9]{4}$", description="Last 4 digits of the phone.")


class LinkLab(BaseModel):
    """Shown before the patient proves anything: the lab, never the patient."""

    name: str
    phone: str | None


class LinkState(BaseModel):
    lab: LinkLab
    state: Literal["ready", "expired", "replaced", "locked", "blocked", "unavailable"]
    locked_until: datetime | None = None


class PublicRow(BaseModel):
    name: str
    value: str
    flag: str
    unit: str
    range: str
    calculated: bool
    was: str | None


class PublicTest(BaseModel):
    name: str
    rows: list[PublicRow]


class PublicResult(BaseModel):
    """What a patient sees after the phone check (PAGES 36)."""

    lab: LinkLab
    lab_address: str | None
    section: str
    patient_name: str
    sex: str
    age: str
    barcode: str
    collected_at: datetime | None
    released_at: datetime | None
    amended: bool
    reasons: list[str]
    tests: list[PublicTest]
    report_ready: bool


class LinkOpened(BaseModel):
    grant: str = Field(description="Opens this link's PDF for 15 minutes.")
    result: PublicResult


class GrantIn(BaseModel):
    grant: str = Field(min_length=20, max_length=2000)
