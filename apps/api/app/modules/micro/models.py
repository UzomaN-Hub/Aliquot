"""The lab's microbiology lists (decision 056). Configuration, not clinical records:
what a report says about an organism or antibiotic is copied onto the report."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import pg_enum
from app.core.ids import uuid7


class Organism(Base):
    __tablename__ = "organisms"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    name: Mapped[str]
    gram: Mapped[str]  # 'pos', 'neg' or 'n/a' (fungi, and organisms not Gram-stained)
    active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Antibiotic(Base):
    __tablename__ = "antibiotics"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    name: Mapped[str]
    class_: Mapped[str] = mapped_column("class")
    active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AntibioticPanel(Base):
    __tablename__ = "antibiotic_panels"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    name: Mapped[str]
    active: Mapped[bool] = mapped_column(server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AntibioticPanelItem(Base):
    __tablename__ = "antibiotic_panel_items"

    lab_id: Mapped[UUID] = mapped_column(primary_key=True)
    panel_id: Mapped[UUID] = mapped_column(primary_key=True)
    antibiotic_id: Mapped[UUID] = mapped_column(primary_key=True)
    sort: Mapped[int] = mapped_column(server_default="0")


# ── The work on a culture (decision 057) ─────────────────────────────────
class MicroStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    PRELIMINARY = "preliminary"  # a preliminary report is out (Stage 14)
    FINAL = "final"
    AMENDED = "amended"


class MicroStage(StrEnum):
    """How far the work has gone, for the worklist and the report."""

    MICROSCOPY = "microscopy"
    CULTURE = "culture"
    IDENTIFICATION = "identification"
    SENSITIVITY = "sensitivity"


class MicroReport(Base):
    """One test on one sample: where its work stands and which version is current."""

    __tablename__ = "micro_reports"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    sample_id: Mapped[UUID]
    test_id: Mapped[UUID]
    status: Mapped[MicroStatus] = mapped_column(
        pg_enum(MicroStatus, "micro_status"), default=MicroStatus.IN_PROGRESS
    )
    stage: Mapped[MicroStage] = mapped_column(
        pg_enum(MicroStage, "micro_stage"), default=MicroStage.MICROSCOPY
    )
    current_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Decision 059: the latest preliminary report, and the final verification.
    preliminary_at: Mapped[datetime | None]
    preliminary_by: Mapped[UUID | None]
    verified_at: Mapped[datetime | None]
    verified_by: Mapped[UUID | None]
    released_at: Mapped[datetime | None]


class MicroVersion(Base):
    """The whole worksheet as saved once. Never changed: the database allows only
    INSERT and SELECT on this table (migration 0028)."""

    __tablename__ = "micro_versions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    report_id: Mapped[UUID]
    version: Mapped[int]
    stage: Mapped[MicroStage] = mapped_column(pg_enum(MicroStage, "micro_stage"))
    work: Mapped[dict[str, Any]] = mapped_column(JSONB)
    entered_by: Mapped[UUID]
    entered_at: Mapped[datetime] = mapped_column(server_default=func.now())
    reason: Mapped[str | None]
