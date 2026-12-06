from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import pg_enum
from app.core.ids import uuid7


class ReportKind(StrEnum):
    PRELIMINARY = "preliminary"  # microbiology, Stage 14
    FINAL = "final"
    AMENDED = "amended"


class ReportPdf(Base):
    """A PDF made for a sample (decision 041). Never changed or deleted: each one is
    what was actually sent."""

    __tablename__ = "reports_pdf"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    sample_id: Mapped[UUID]
    version: Mapped[int]
    kind: Mapped[ReportKind] = mapped_column(pg_enum(ReportKind, "report_kind"))
    storage_key: Mapped[str]
    sha256: Mapped[str]
    size_bytes: Mapped[int]
    source_event_id: Mapped[UUID]
    generated_at: Mapped[datetime] = mapped_column(server_default=func.now())
