from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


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
