from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Gram = Literal["pos", "neg", "n/a"]


class OrganismOut(BaseModel):
    id: UUID
    name: str
    gram: Gram
    active: bool


class NewOrganism(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    gram: Gram


class OrganismUpdate(BaseModel):
    """Only the fields sent change. Retire with active=false: it stays on old reports."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    gram: Gram | None = None
    active: bool | None = None


class AntibioticOut(BaseModel):
    id: UUID
    name: str
    drug_class: str = Field(description="e.g. Cephalosporins")
    active: bool


class NewAntibiotic(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    drug_class: str = Field(min_length=2, max_length=80)


class AntibioticUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    drug_class: str | None = Field(default=None, min_length=2, max_length=80)
    active: bool | None = None


class PanelOut(BaseModel):
    id: UUID
    name: str
    active: bool
    antibiotic_ids: list[UUID] = Field(description="In the order the bench reads them.")


class PanelIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    antibiotic_ids: list[UUID] = Field(min_length=1, max_length=40)
    active: bool = True


class MicroLists(BaseModel):
    organisms: list[OrganismOut]
    antibiotics: list[AntibioticOut]
    panels: list[PanelOut]


class ListsLoaded(BaseModel):
    organisms: int
    antibiotics: int
    panels: int
