from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import SECTION, Section, pg_enum
from app.core.ids import uuid7


class SampleStatus(StrEnum):
    AWAITING_COLLECTION = "awaiting_collection"
    COLLECTED = "collected"
    RECEIVED = "received"
    REJECTED = "rejected"
    IN_PROGRESS = "in_progress"
    RESULTED = "resulted"
    RELEASED = "released"


SAMPLE_STATUS = pg_enum(SampleStatus, "sample_status")


class Sample(Base):
    """One container: a section's tests that share a specimen type."""

    __tablename__ = "samples"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        UniqueConstraint("lab_id", "barcode"),
        ForeignKeyConstraint(["lab_id", "request_id"], ["requests.lab_id", "requests.id"]),
        ForeignKeyConstraint(
            ["lab_id", "specimen_type_id"], ["specimen_types.lab_id", "specimen_types.id"]
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    request_id: Mapped[UUID]
    barcode: Mapped[str]
    section: Mapped[Section] = mapped_column(SECTION)
    specimen_type_id: Mapped[UUID]
    specimen_name: Mapped[str]
    container: Mapped[str]
    status: Mapped[SampleStatus] = mapped_column(
        SAMPLE_STATUS, server_default=SampleStatus.AWAITING_COLLECTION.value
    )
    collected_at: Mapped[datetime | None]
    collected_by: Mapped[UUID | None]
    received_at: Mapped[datetime | None]
    received_by: Mapped[UUID | None]
    rejected_at: Mapped[datetime | None]
    rejected_by: Mapped[UUID | None]
    rejection_reason: Mapped[str | None]
    due_at: Mapped[datetime | None]
    recollection_of_id: Mapped[UUID | None]
    is_stat: Mapped[bool] = mapped_column(server_default="false")  # copied (decision 036)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SampleTest(Base):
    __tablename__ = "sample_tests"
    __table_args__ = (
        ForeignKeyConstraint(["lab_id", "sample_id"], ["samples.lab_id", "samples.id"]),
        ForeignKeyConstraint(["lab_id", "test_id"], ["tests.lab_id", "tests.id"]),
    )

    lab_id: Mapped[UUID] = mapped_column(primary_key=True)
    sample_id: Mapped[UUID] = mapped_column(primary_key=True)
    test_id: Mapped[UUID] = mapped_column(primary_key=True)
    test_code: Mapped[str]


class SampleEvent(Base):
    """One status change. Append-only: the sample's timeline and turnaround times."""

    __tablename__ = "sample_events"
    __table_args__ = (
        ForeignKeyConstraint(["lab_id", "sample_id"], ["samples.lab_id", "samples.id"]),
        ForeignKeyConstraint(["lab_id", "by_user"], ["users.lab_id", "users.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    sample_id: Mapped[UUID]
    from_status: Mapped[SampleStatus | None] = mapped_column(SAMPLE_STATUS)
    to_status: Mapped[SampleStatus] = mapped_column(SAMPLE_STATUS)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    by_user: Mapped[UUID | None]
    note: Mapped[str | None]
