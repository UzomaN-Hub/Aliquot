from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.enums import SECTION, Section, pg_enum
from app.core.ids import uuid7


class Priority(StrEnum):
    ROUTINE = "routine"
    STAT = "stat"


class PaymentStatus(StrEnum):
    AWAITING = "awaiting"
    PAID = "paid"
    PAY_LATER = "pay_later"


class PaymentMethod(StrEnum):
    CASH = "cash"
    TRANSFER = "transfer"
    POS = "pos"


class LabNoCounter(Base):
    """The last lab number given out today, per lab (bumped atomically)."""

    __tablename__ = "lab_no_counters"

    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    last: Mapped[int]


class LabRequest(Base):
    """One visit's tests for one patient. Prices are copied onto its items."""

    __tablename__ = "requests"
    __table_args__ = (
        UniqueConstraint("lab_id", "id"),
        UniqueConstraint("lab_id", "lab_no"),
        ForeignKeyConstraint(["lab_id", "patient_id"], ["patients.lab_id", "patients.id"]),
        ForeignKeyConstraint(["lab_id", "doctor_id"], ["doctors.lab_id", "doctors.id"]),
        ForeignKeyConstraint(["lab_id", "created_by"], ["users.lab_id", "users.id"]),
        ForeignKeyConstraint(["lab_id", "paid_by"], ["users.lab_id", "users.id"]),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid7)
    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"))
    lab_no: Mapped[str]
    patient_id: Mapped[UUID]
    doctor_id: Mapped[UUID | None]
    priority: Mapped[Priority] = mapped_column(
        pg_enum(Priority, "request_priority"), server_default=Priority.ROUTINE.value
    )
    clinical_details: Mapped[str | None]
    amount_kobo: Mapped[int]
    payment_status: Mapped[PaymentStatus] = mapped_column(
        pg_enum(PaymentStatus, "payment_status"), server_default=PaymentStatus.AWAITING.value
    )
    payment_method: Mapped[PaymentMethod | None] = mapped_column(
        pg_enum(PaymentMethod, "payment_method")
    )
    paid_at: Mapped[datetime | None]
    paid_by: Mapped[UUID | None]
    pay_later_reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[UUID]


class RequestItem(Base):
    """A test on a request, with its price, code and name as they were at the time."""

    __tablename__ = "request_items"
    __table_args__ = (
        ForeignKeyConstraint(["lab_id", "request_id"], ["requests.lab_id", "requests.id"]),
        ForeignKeyConstraint(["lab_id", "test_id"], ["tests.lab_id", "tests.id"]),
    )

    lab_id: Mapped[UUID] = mapped_column(primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    test_id: Mapped[UUID] = mapped_column(primary_key=True)
    section: Mapped[Section] = mapped_column(SECTION)
    price_kobo: Mapped[int]
    test_code: Mapped[str]
    test_name: Mapped[str]
