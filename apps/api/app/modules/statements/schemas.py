from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.core.enums import Section


class StatementRequest(BaseModel):
    period_from: date
    period_to: date
    sections: list[Section] = Field(min_length=1, max_length=3)
    kind: Literal["summary", "detailed"]
    code: str = Field(min_length=6, max_length=7, description="The authenticator code, now.")

    @model_validator(mode="after")
    def _period(self) -> "StatementRequest":
        if self.period_from > self.period_to:
            raise ValueError("The period ends before it starts.")
        if (self.period_to - self.period_from).days > 366:
            raise ValueError("A statement covers a year at most.")
        return self


class DownloadRequest(BaseModel):
    code: str = Field(min_length=6, max_length=7)
    reason: str = Field(min_length=10, max_length=500, description="Why it leaves the system.")


class StatementOut(BaseModel):
    id: UUID
    kind: str
    period_from: date
    period_to: date
    sections: list[Section]
    status: str
    requested_by: str
    requested_at: datetime
    ready_at: datetime | None


class StatementView(StatementOut):
    """The statement itself, for the screen. Only the Manager; every view is audited."""

    data: dict[str, Any] | None
    viewer: str = Field(description="For the watermark: who is looking.")
    viewed_at: datetime
