"""The lab's microbiology lists (decision 056). Configuration, not clinical records:
what a report says about an organism or antibiotic is copied onto the report."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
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
