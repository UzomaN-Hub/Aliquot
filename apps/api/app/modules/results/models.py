from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import pg_enum
from app.core.ids import uuid7


class TestRunStatus(StrEnum):
    PENDING = "pending"
    ENTERED = "entered"
    VERIFIED = "verified"
    RELEASED = "released"
    AMENDED = "amended"


class ResultFlag(StrEnum):
    NORMAL = "N"
    HIGH = "H"
    LOW = "L"
    CRITICAL_HIGH = "CH"
    CRITICAL_LOW = "CL"
    ABNORMAL = "ABN"


class TestRun(Base):
    """One test on one sample (e.g. E/U/Cr on 261205-0001-CP2)."""

    __tablename__ = "test_runs"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        UniqueConstraint("lab_id", "sample_id", "test_id"),
        ForeignKeyConstraint(["lab_id", "sample_id"], ["samples.lab_id", "samples.id"]),
        ForeignKeyConstraint(["lab_id", "test_id"], ["tests.lab_id", "tests.id"]),
    )
    __test__ = False  # not a pytest test class, despite the name

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    sample_id: Mapped[UUID]
    test_id: Mapped[UUID]
    status: Mapped[TestRunStatus] = mapped_column(
        pg_enum(TestRunStatus, "test_run_status"), server_default=TestRunStatus.PENDING.value
    )
    current_version: Mapped[int] = mapped_column(server_default="0")
    entered_at: Mapped[datetime | None]
    entered_by: Mapped[UUID | None]
    verified_at: Mapped[datetime | None]  # decision 038
    verified_by: Mapped[UUID | None]
    released_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Result(Base):
    """One parameter's value at one version. Never edited: a new save adds a row."""

    __tablename__ = "results"
    __table_args__ = (
        ForeignKeyConstraint(["lab_id", "test_run_id"], ["test_runs.lab_id", "test_runs.id"]),
        ForeignKeyConstraint(["lab_id", "parameter_id"], ["parameters.lab_id", "parameters.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    test_run_id: Mapped[UUID]
    parameter_id: Mapped[UUID]
    version: Mapped[int]
    parameter_code: Mapped[str]
    parameter_name: Mapped[str]
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    value_text: Mapped[str | None]
    unit: Mapped[str | None]
    ref_low: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    ref_high: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    crit_low: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    crit_high: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    range_note: Mapped[str | None]
    flag: Mapped[ResultFlag | None] = mapped_column(pg_enum(ResultFlag, "result_flag"))
    is_calculated: Mapped[bool] = mapped_column(server_default="false")
    is_current: Mapped[bool] = mapped_column(server_default="true")
    entered_by: Mapped[UUID]
    entered_at: Mapped[datetime] = mapped_column(server_default=func.now())
    amend_reason: Mapped[str | None]
