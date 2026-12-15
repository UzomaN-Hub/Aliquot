from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section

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


# ── The worksheet (decision 057) ─────────────────────────────────────────
Short = str | None  # a short reading, typed as the bench says it: "10-15 /HPF", "Nil"


def _short(description: str) -> Any:
    return Field(default=None, max_length=120, description=description)


class Macroscopy(BaseModel):
    appearance: Short = _short("e.g. Clear, Turbid, Bloody, Formed, Watery, Purulent")
    note: str | None = Field(default=None, max_length=300)


class Microscopy(BaseModel):
    """Wet preparation. Any field may be left out: not every specimen has every one."""

    pus_cells: Short = _short("e.g. 10-15 /HPF")
    red_cells: Short = _short("e.g. 2-4 /HPF")
    epithelial_cells: Short = _short("e.g. Few")
    yeast_cells: Short = _short("e.g. Seen, Not seen")
    casts: Short = _short("e.g. Granular casts seen")
    crystals: Short = _short("e.g. Calcium oxalate")
    parasites: Short = _short("e.g. Trichomonas vaginalis seen; ova of Ascaris")
    other: Short = _short("Anything else seen")


class GramFinding(BaseModel):
    """One kind of organism seen on the Gram stain."""

    reaction: Literal["pos", "neg"]
    shape: Literal["cocci", "bacilli", "coccobacilli", "diplococci"]
    arrangement: Literal["clusters", "chains", "pairs", "singles"] | None = None
    amount: Literal["scanty", "few", "moderate", "many"]


class Culture(BaseModel):
    result: Literal["pending", "no_growth", "growth", "mixed_growth", "contaminated"] = Field(
        default="pending", description="pending until the plates are read"
    )
    media: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        default_factory=list, max_length=10
    )
    incubated_hours: int | None = Field(default=None, ge=0, le=240)
    note: str | None = Field(default=None, max_length=300)


class Susceptibility(BaseModel):
    """One antibiotic against one isolate (decision 058). `result` is None until read.
    The name is copied in by the server from the lab's own list, never taken from
    the browser, so the report says what the lab's list said when it was saved."""

    antibiotic_id: UUID
    antibiotic: str = Field(default="", max_length=120, description="Filled in by the server.")
    result: Literal["S", "I", "R"] | None = None
    zone_mm: int | None = Field(default=None, ge=0, le=60)
    mic: str | None = Field(default=None, max_length=20, description="e.g. <=0.25, 8")


class Isolate(BaseModel):
    """An organism grown from the culture, and its sensitivities (decision 058)."""

    organism_id: UUID
    organism: str = Field(default="", max_length=120, description="Filled in by the server.")
    gram: str = Field(default="", max_length=3, description="Filled in by the server.")
    growth: Literal["scanty", "light", "moderate", "heavy"]
    colony_count: str | None = Field(
        default=None, max_length=40, description="e.g. >10^5 CFU/mL (urine)"
    )
    panel: str | None = Field(
        default=None, max_length=120, description="The panel the antibiotics came from."
    )
    susceptibilities: list[Susceptibility] = Field(default_factory=list, max_length=40)


class MicroWork(BaseModel):
    """The whole worksheet. Saved as one version each time (never edited)."""

    macroscopy: Macroscopy = Field(default_factory=Macroscopy)
    microscopy: Microscopy = Field(default_factory=Microscopy)
    gram_stain: list[GramFinding] = Field(default_factory=list, max_length=6)
    culture: Culture = Field(default_factory=Culture)
    isolates: list[Isolate] = Field(default_factory=list, max_length=4)
    comment: str | None = Field(default=None, max_length=1000)


class SaveWork(BaseModel):
    work: MicroWork
    expected_version: int = Field(
        ge=0, description="The version on screen: refused if someone saved since (409)."
    )


class AmendWork(SaveWork):
    """A correction after the final report, with the reason (decision 059)."""

    reason: str = Field(min_length=3, max_length=500, description="Printed on the report.")


class SendBack(BaseModel):
    note: str = Field(min_length=3, max_length=500, description="What to check or redo.")


class VersionOut(BaseModel):
    version: int
    stage: str
    entered_by: str
    entered_at: datetime
    reason: str | None = Field(default=None, description="Why, for an amendment.")


class MicroTestOut(BaseModel):
    test_id: UUID
    code: str
    name: str
    status: str = Field(description="in_progress until a report goes out (Stage 14)")
    stage: str
    version: int = Field(description="0: nothing saved yet")
    work: MicroWork
    history: list[VersionOut] = Field(description="Newest first.")
    preliminary_at: datetime | None = None
    preliminary_by: str | None = None
    verified_by: str | None = None
    released_at: datetime | None = None


class MicroSheet(BaseModel):
    sample_id: UUID
    barcode: str
    section: Section
    status: str
    is_stat: bool
    specimen_name: str
    received_at: datetime | None
    due_at: datetime | None
    lab_no: str
    clinical_details: str | None
    patient_name: str
    sex: str
    date_of_birth: date
    tests: list[MicroTestOut]


class ReadyOut(BaseModel):
    status: str
