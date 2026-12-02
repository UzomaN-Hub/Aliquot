from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Computed, ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import pg_enum
from app.core.ids import uuid7


class Sex(StrEnum):
    MALE = "M"
    FEMALE = "F"


class Patient(Base):
    """A patient of one lab. Never deleted; duplicates are merged (later)."""

    __tablename__ = "patients"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        ForeignKeyConstraint(["lab_id", "created_by"], ["users.lab_id", "users.id"]),
        ForeignKeyConstraint(["lab_id", "updated_by"], ["users.lab_id", "users.id"]),
        ForeignKeyConstraint(["lab_id", "merged_into_id"], ["patients.lab_id", "patients.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    hospital_no: Mapped[str | None]
    surname: Mapped[str]
    other_names: Mapped[str]
    sex: Mapped[Sex] = mapped_column(pg_enum(Sex, "patient_sex"))
    date_of_birth: Mapped[date]
    dob_estimated: Mapped[bool] = mapped_column(server_default="false")
    phone: Mapped[str | None]
    email: Mapped[str | None]
    address: Mapped[str | None]
    search_name: Mapped[str] = mapped_column(
        Computed("lower(surname || ' ' || other_names)", persisted=True)
    )
    merged_into_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[UUID]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_by: Mapped[UUID | None]


class Doctor(Base):
    """A referring doctor (FLOWS §3: pick or add with phone). Escalation reaches them first."""

    __tablename__ = "doctors"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        ForeignKeyConstraint(["lab_id", "created_by"], ["users.lab_id", "users.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    name: Mapped[str]
    phone: Mapped[str | None]
    facility: Mapped[str | None]
    ward_or_clinic: Mapped[str | None]
    search_name: Mapped[str] = mapped_column(
        Computed("lower(name || ' ' || coalesce(facility, ''))", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[UUID]
