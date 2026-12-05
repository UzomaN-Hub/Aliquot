from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import Section


class RangeShown(BaseModel):
    """The range this patient's results are judged against (sex and age chosen)."""

    low: float | None
    high: float | None
    critical_low: float | None
    critical_high: float | None


class CurrentValue(BaseModel):
    value: str = Field(description="As stored, already rounded to the parameter's decimals.")
    flag: str | None
    version: int
    entered_at: datetime


class SheetParameter(BaseModel):
    id: UUID
    code: str
    name: str
    unit: str | None
    decimals: int
    value_type: str
    choices: list[str] | None
    formula: str | None
    range: RangeShown | None
    range_note: str | None = Field(description="Why there's no flag, when there's no range.")
    current: CurrentValue | None
    calc_note: str | None = Field(description="Why a calculated value isn't shown.")


class SheetTest(BaseModel):
    id: UUID
    code: str
    name: str
    status: str
    parameters: list[SheetParameter]


class SheetPatient(BaseModel):
    name: str
    sex: str
    date_of_birth: date
    dob_estimated: bool
    age_days: int = Field(description="At collection: what the ranges were chosen by.")
    age_years: int


class EntrySheet(BaseModel):
    """Result entry for one sample (PAGES 21). Patient details only in this body."""

    sample_id: UUID
    barcode: str
    section: Section
    status: str
    is_stat: bool
    lab_no: str
    clinical_details: str | None
    received_at: datetime | None
    due_at: datetime | None
    patient: SheetPatient
    tests: list[SheetTest]
    can_edit: bool


class ValueIn(BaseModel):
    parameter_id: UUID
    value: str = Field(min_length=1, max_length=500)


class TestValuesIn(BaseModel):
    test_id: UUID
    values: list[ValueIn] = Field(max_length=100)


class SaveResultsRequest(BaseModel):
    tests: list[TestValuesIn] = Field(min_length=1, max_length=50)
