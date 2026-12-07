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


class LinkAudience(StrEnum):
    PATIENT = "patient"
    DOCTOR = "doctor"  # critical-alert acknowledgement, Stage 10


class ResultLink(Base):
    """A patient's way in to one sample's released results (decision 043). Only the
    token's SHA-256 is kept; the link itself exists once, in the patient's message."""

    __tablename__ = "result_links"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    sample_id: Mapped[UUID]
    audience: Mapped[LinkAudience] = mapped_column(pg_enum(LinkAudience, "link_audience"))
    token_hash: Mapped[str]
    expires_at: Mapped[datetime]
    failed_attempts: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]
    first_opened_at: Mapped[datetime | None]
    last_opened_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    created_by: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
