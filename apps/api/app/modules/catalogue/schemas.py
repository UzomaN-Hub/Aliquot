from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.core.enums import Section
from app.modules.catalogue.models import RangeSex, ValueType

Limit = Decimal | None
LIMIT = Field(default=None, max_digits=12, decimal_places=4)


class TestSummary(BaseModel):
    id: UUID
    section: Section
    code: str
    name: str
    specimen: str
    price_kobo: int | None = Field(description="Whole kobo; null until the lab sets a price.")
    tat_minutes: int
    active: bool
    parameter_count: int


class RangeOut(BaseModel):
    sex: RangeSex
    age_min_days: int
    age_max_days: int | None
    low: float | None
    high: float | None
    critical_low: float | None
    critical_high: float | None


class ParameterOut(BaseModel):
    id: UUID
    code: str
    name: str
    unit: str | None
    decimals: int
    value_type: ValueType
    formula: str | None = Field(description="Set for calculated values; not typed in.")
    choices: list[str] | None = Field(default=None, description="The answers of a choice field.")
    ranges: list[RangeOut]


class TestDetail(TestSummary):
    container: str
    parameters: list[ParameterOut]


class DefaultsLoaded(BaseModel):
    added: list[str] = Field(description="Codes of the tests added now.")
    already_there: list[str] = Field(description="Codes the lab had already: left as they are.")


class UpdateTestRequest(BaseModel):
    """Only the fields sent change."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    price_kobo: int | None = Field(default=None, ge=0, le=100_000_000_00)
    tat_minutes: int | None = Field(default=None, ge=1, le=43_200)
    active: bool | None = None


class UpdateParameterRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    decimals: int | None = Field(default=None, ge=0, le=4)


class RangeIn(BaseModel):
    sex: RangeSex = RangeSex.ANY
    age_min_days: int = Field(default=0, ge=0, le=54_750)
    age_max_days: int | None = Field(default=None, ge=1, le=54_750)
    low: Limit = LIMIT
    high: Limit = LIMIT
    critical_low: Limit = LIMIT
    critical_high: Limit = LIMIT


class ReplaceRangesRequest(BaseModel):
    """The parameter's full set of ranges. The current set is retired, not deleted."""

    ranges: list[RangeIn] = Field(max_length=20)


# ── Labs add their own tests (decision 032) ──────────────────────────────
CODE_PATTERN = r"^[A-Za-z0-9_]{1,20}$"


class SpecimenOut(BaseModel):
    id: UUID
    code: str
    name: str
    container: str


class UpdateSpecimenRequest(BaseModel):
    """Rename a specimen or its container to match the lab's own tubes (decision 048)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    container: str | None = Field(default=None, min_length=1, max_length=100)


class NewSpecimen(BaseModel):
    name: str = Field(min_length=1, max_length=100, description="e.g. Whole blood")
    container: str = Field(min_length=1, max_length=100, description="e.g. EDTA (purple top)")


class NewParameter(BaseModel):
    code: str = Field(pattern=CODE_PATTERN, description="Short, e.g. HB. Stored in capitals.")
    name: str = Field(min_length=1, max_length=200)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    decimals: int = Field(default=0, ge=0, le=4)
    value_type: ValueType = ValueType.NUMERIC
    choices: list[str] | None = Field(
        default=None, max_length=30, description="Only for `choice`: the allowed answers."
    )

    @model_validator(mode="after")
    def _choices_fit(self) -> "NewParameter":
        self.code = self.code.upper()
        if self.value_type is ValueType.CHOICE:
            cleaned = [c.strip() for c in self.choices or [] if c.strip()]
            if len(cleaned) < 2 or len(set(cleaned)) != len(cleaned):
                raise ValueError("A choice field needs at least two different answers.")
            if any(len(c) > 50 for c in cleaned):
                raise ValueError("Each answer must be 50 characters or fewer.")
            self.choices = cleaned
        elif self.choices:
            raise ValueError("Only a choice field has a list of answers.")
        if self.value_type is not ValueType.NUMERIC:
            self.unit, self.decimals = None, 0
        return self


class AddTestRequest(BaseModel):
    section: Section
    code: str = Field(pattern=CODE_PATTERN, description="Short, e.g. FBC. Stored in capitals.")
    name: str = Field(min_length=1, max_length=200)
    specimen_type_id: UUID | None = None
    new_specimen: NewSpecimen | None = None
    tat_minutes: int = Field(ge=1, le=43_200)
    price_kobo: int | None = Field(default=None, ge=0, le=100_000_000_00)
    parameters: list[NewParameter] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _one_specimen(self) -> "AddTestRequest":
        self.code = self.code.upper()
        if (self.specimen_type_id is None) == (self.new_specimen is None):
            raise ValueError("Choose a specimen type, or add a new one (not both).")
        codes = [p.code for p in self.parameters]
        if len(set(codes)) != len(codes):
            raise ValueError("Each result field needs its own code.")
        return self
