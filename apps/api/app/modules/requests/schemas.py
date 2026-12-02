from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section
from app.modules.requests.models import PaymentMethod, PaymentStatus, Priority


class DoctorRef(BaseModel):
    id: UUID
    name: str
    facility: str | None


class RequestItemOut(BaseModel):
    test_id: UUID
    code: str
    name: str
    section: Section
    price_kobo: int = Field(description="As it was when the request was made.")


class ContainerOut(BaseModel):
    """One container to collect (decision 033)."""

    id: UUID
    barcode: str
    section: Section
    specimen_name: str
    container: str
    status: str
    tests: list[str]
    collected_at: datetime | None
    rejection_reason: str | None


class RequestOut(BaseModel):
    id: UUID
    lab_no: str
    patient_id: UUID
    doctor: DoctorRef | None = Field(description="None: self-referred.")
    priority: Priority
    clinical_details: str | None
    amount_kobo: int
    payment_status: PaymentStatus
    payment_method: PaymentMethod | None
    paid_at: datetime | None
    pay_later_reason: str | None
    created_at: datetime
    items: list[RequestItemOut]
    containers: list[ContainerOut]


class CreateRequest(BaseModel):
    """Patient data (clinical details) travels in the body only, never a URL."""

    patient_id: UUID
    doctor_id: UUID | None = None
    priority: Priority = Priority.ROUTINE
    clinical_details: str | None = Field(default=None, max_length=2000)
    test_ids: list[UUID] = Field(min_length=1, max_length=40)


class PaymentRequest(BaseModel):
    method: PaymentMethod
    amount_kobo: int = Field(
        ge=0,
        description="The total Front Desk saw and took. Must match the request's total, so "
        "nobody records a payment against an amount they weren't shown.",
    )


class PayLaterRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500, description="e.g. the HMO or company.")


class LabelOut(BaseModel):
    barcode: str
    barcode_image: str = Field(description="Code 128 as an SVG data: URI, for <img>.")
    section: Section
    specimen_name: str
    container: str
    tests: list[str]


class LabelsOut(BaseModel):
    """Everything printed on the labels. Patient details travel only in this body."""

    lab_no: str
    priority: Priority
    created_at: datetime
    patient_name: str
    sex: str
    date_of_birth: date
    dob_estimated: bool
    hospital_no: str | None
    labels: list[LabelOut]
