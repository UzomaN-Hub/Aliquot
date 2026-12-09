from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section


class AlertDoctor(BaseModel):
    name: str
    phone: str | None
    facility: str | None


class AlertOut(BaseModel):
    """One critical result and where its alert stands (PAGES 10, decision 045)."""

    id: UUID
    sample_id: UUID
    barcode: str
    section: Section
    lab_no: str
    patient_name: str
    parameter: str
    value: str
    unit: str | None
    flag: str
    doctor: AlertDoctor | None
    status: Literal["open", "acknowledged", "withdrawn"]
    level: int = Field(description="1 requesting doctor, 2 Chief Scientists, 3 Manager.")
    raised_at: datetime
    next_escalation_at: datetime | None
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    acknowledged_how: str | None


class AlertsOut(BaseModel):
    open: list[AlertOut]
    recent: list[AlertOut] = Field(description="Closed in the last 7 days, newest first.")
    needs_you: int = Field(description="Open alerts that have reached you: drives the banner.")


class AcknowledgeRequest(BaseModel):
    how: str = Field(
        min_length=3,
        max_length=300,
        description="How it was handled, e.g. 'Phoned Dr Adeyemi at 10:42'.",
    )
