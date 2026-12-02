from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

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
