from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import SECTION, Section, pg_enum
from app.core.ids import uuid7


class AlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    WITHDRAWN = "withdrawn"  # the value was corrected and is no longer critical


class AlertLevel:
    DOCTOR = 1
    CHIEF = 2
    MANAGER = 3


class CriticalAlert(Base):
    """One critical result and who has been told (FLOWS §6, decision 045)."""

    __tablename__ = "critical_alerts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID]
    sample_id: Mapped[UUID]
    result_id: Mapped[UUID]
    section: Mapped[Section] = mapped_column(SECTION)
    parameter_code: Mapped[str]
    doctor_id: Mapped[UUID | None]
    status: Mapped[AlertStatus] = mapped_column(
        pg_enum(AlertStatus, "alert_status"), default=AlertStatus.OPEN
    )
    level: Mapped[int]
    raised_at: Mapped[datetime] = mapped_column(server_default=func.now())
    next_escalation_at: Mapped[datetime | None]
    acknowledged_at: Mapped[datetime | None]
    acknowledged_by: Mapped[UUID | None]
    acknowledged_how: Mapped[str | None]
    closed_at: Mapped[datetime | None]
