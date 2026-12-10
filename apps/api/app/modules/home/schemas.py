from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section


class ReadyItem(BaseModel):
    """A released result to hand over: print it, or give the patient their link."""

    sample_id: UUID
    barcode: str
    request_id: UUID
    lab_no: str
    patient_name: str
    has_phone: bool = Field(description="A result link needs the patient's phone number.")
    section: Section
    tests: list[str]
    released_at: datetime
    link_made_at: datetime | None = Field(description="When the patient's working link was made.")


class CollectItem(BaseModel):
    sample_id: UUID
    barcode: str
    request_id: UUID
    lab_no: str
    patient_name: str
    section: Section
    tests: list[str]
    since: datetime


class PayItem(BaseModel):
    request_id: UUID
    lab_no: str
    patient_name: str
    amount_kobo: int
    since: datetime


class FrontDeskHome(BaseModel):
    ready: list[ReadyItem]
    to_collect: list[CollectItem]
    to_pay: list[PayItem]
    ready_days: int = Field(description="Results released in this many days are listed.")


class BenchSection(BaseModel):
    section: Section
    waiting: int = Field(description="Received or in progress.")
    overdue: int = Field(description="Waiting and past the time it was due.")
    stat: int
    to_verify: int | None = Field(description="Chief Scientists only: results to verify.")


class BenchHome(BaseModel):
    sections: list[BenchSection]


class Today(BaseModel):
    since: datetime = Field(description="The lab's midnight, as UTC.")
    requests: int
    received: int
    released: int
    rejected: int
    paid_kobo: int
