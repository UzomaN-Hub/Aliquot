"""Lab statements (decision 060)."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import SECTION, Section, pg_enum
from app.core.ids import uuid7


class StatementKind(StrEnum):
    SUMMARY = "summary"  # counts only
    DETAILED = "detailed"  # counts plus one line per sample, with the patient


class StatementStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class Statement(Base):
    __tablename__ = "statements"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    kind: Mapped[StatementKind] = mapped_column(pg_enum(StatementKind, "statement_kind"))
    period_from: Mapped[date]
    period_to: Mapped[date]
    sections: Mapped[list[Section]] = mapped_column(ARRAY(SECTION))
    status: Mapped[StatementStatus] = mapped_column(
        pg_enum(StatementStatus, "statement_status"), default=StatementStatus.PENDING
    )
    data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pdf_key: Mapped[str | None]
    pdf_sha256: Mapped[str | None]
    requested_by: Mapped[UUID]
    requested_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ready_at: Mapped[datetime | None]
