from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, Numeric, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import SECTION, Section, pg_enum
from app.core.ids import uuid7


class ValueType(StrEnum):
    NUMERIC = "numeric"
    TEXT = "text"
    CHOICE = "choice"


class RangeSex(StrEnum):
    MALE = "M"
    FEMALE = "F"
    ANY = "any"


class Formula(StrEnum):
    """The only calculated values (SCOPE.md). Each has a tested implementation."""

    ANION_GAP = "anion_gap"
    EGFR_CKD_EPI_2021 = "egfr_ckd_epi_2021"
    LDL_FRIEDEWALD = "ldl_friedewald"
    # Haematology: absolute count = WBC times percentage / 100 (decision 047).
    ABS_NEUTROPHILS = "abs_neutrophils"
    ABS_LYMPHOCYTES = "abs_lymphocytes"
    ABS_MONOCYTES = "abs_monocytes"
    ABS_EOSINOPHILS = "abs_eosinophils"
    ABS_BASOPHILS = "abs_basophils"


class SpecimenType(Base):
    __tablename__ = "specimen_types"
    __table_args__ = (UniqueConstraint("lab_id", "id"), UniqueConstraint("lab_id", "code"))

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    code: Mapped[str]
    name: Mapped[str]
    container: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Test(Base):
    """A test the lab offers (e.g. E/U/Cr). Never deleted: switched off instead."""

    __tablename__ = "tests"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        UniqueConstraint("lab_id", "code"),
        ForeignKeyConstraint(
            ["lab_id", "section"], ["lab_sections.lab_id", "lab_sections.section"]
        ),
        ForeignKeyConstraint(
            ["lab_id", "specimen_type_id"], ["specimen_types.lab_id", "specimen_types.id"]
        ),
        ForeignKeyConstraint(["lab_id", "updated_by"], ["users.lab_id", "users.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    section: Mapped[Section] = mapped_column(SECTION)
    code: Mapped[str]
    name: Mapped[str]
    specimen_type_id: Mapped[UUID]
    price_kobo: Mapped[int | None]
    tat_minutes: Mapped[int]
    active: Mapped[bool] = mapped_column(server_default="true")
    sort: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[UUID | None]


class Parameter(Base):
    """One value a test reports (e.g. K in E/U/Cr), with its unit."""

    __tablename__ = "parameters"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        UniqueConstraint("lab_id", "test_id", "code"),
        ForeignKeyConstraint(["lab_id", "test_id"], ["tests.lab_id", "tests.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    test_id: Mapped[UUID]
    code: Mapped[str]
    name: Mapped[str]
    unit: Mapped[str | None]
    decimals: Mapped[int] = mapped_column(server_default="0")
    value_type: Mapped[ValueType] = mapped_column(
        pg_enum(ValueType, "parameter_value_type"), server_default=ValueType.NUMERIC.value
    )
    choices: Mapped[list[Any] | None] = mapped_column(JSONB)
    formula: Mapped[str | None]
    sort: Mapped[int] = mapped_column(server_default="0")


class ReferenceRange(Base):
    """Normal and critical limits for one sex and age band. Retired, never deleted."""

    __tablename__ = "reference_ranges"
    __table_args__ = (
        ForeignKeyConstraint(["lab_id", "parameter_id"], ["parameters.lab_id", "parameters.id"]),
        ForeignKeyConstraint(["lab_id", "created_by"], ["users.lab_id", "users.id"]),
        ForeignKeyConstraint(["lab_id", "retired_by"], ["users.lab_id", "users.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    parameter_id: Mapped[UUID]
    sex: Mapped[RangeSex] = mapped_column(
        pg_enum(RangeSex, "range_sex"), server_default=RangeSex.ANY.value
    )
    age_min_days: Mapped[int] = mapped_column(server_default="0")
    age_max_days: Mapped[int | None]
    low: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    high: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    critical_low: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    critical_high: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[UUID | None]
    retired_at: Mapped[datetime | None]
    retired_by: Mapped[UUID | None]
