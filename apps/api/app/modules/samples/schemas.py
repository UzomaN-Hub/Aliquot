from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section
from app.modules.samples.models import SampleStatus
from app.modules.samples.reasons import RejectionReason


class CollectRequest(BaseModel):
    collected_at: datetime | None = Field(
        default=None, description="When the sample was taken; now if left out."
    )


class RejectRequest(BaseModel):
    reason: RejectionReason
    note: str | None = Field(default=None, max_length=500, description="Needed for 'other'.")


class BenchRequest(BaseModel):
    id: UUID
    lab_no: str
    priority: str
    created_at: datetime
    clinical_details: str | None


class BenchPatient(BaseModel):
    name: str
    sex: str
    date_of_birth: date
    dob_estimated: bool


class SampleOut(BaseModel):
    """A sample as reception sees it. Patient details only in this body."""

    id: UUID
    barcode: str
    section: Section
    specimen_name: str
    container: str
    status: SampleStatus
    tests: list[str]
    collected_at: datetime | None
    received_at: datetime | None
    rejected_at: datetime | None
    rejection_reason: str | None
    due_at: datetime | None
    recollection_of: str | None = Field(description="Barcode of the rejected sample it replaces.")
    recollection: str | None = Field(description="Barcode of the sample that replaces this one.")
    request: BenchRequest
    patient: BenchPatient


class WorklistItem(BaseModel):
    id: UUID
    barcode: str
    status: SampleStatus
    is_stat: bool
    specimen_name: str
    tests: list[str]
    received_at: datetime | None
    due_at: datetime | None
    lab_no: str
    patient_name: str
    sex: str
    date_of_birth: date
    dob_estimated: bool
    sent_back: str | None = Field(
        default=None, description="The Chief Scientist's note, if verification sent it back."
    )


class WorklistOut(BaseModel):
    """A section's bench. Patient details only in this body."""

    section: Section
    items: list[WorklistItem]
    truncated: bool = Field(description="More are waiting than this list shows.")
