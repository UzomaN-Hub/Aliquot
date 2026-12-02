from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.modules.patients.models import Sex

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class PatientOut(BaseModel):
    id: UUID
    hospital_no: str | None
    surname: str
    other_names: str
    sex: Sex
    date_of_birth: date
    dob_estimated: bool
    phone: str | None = Field(description="Digits with country code, e.g. 2348031234567.")
    email: str | None
    address: str | None
    created_at: datetime
    updated_at: datetime


class SearchRequest(BaseModel):
    """In the body, never the URL: names and phones are patient data (CLAUDE.md)."""

    query: str = Field(min_length=2, max_length=100)


class _Identity(BaseModel):
    surname: str = Field(min_length=1, max_length=100)
    other_names: str = Field(min_length=1, max_length=200)
    date_of_birth: date | None = None
    age_value: int | None = Field(default=None, ge=0, le=130)
    age_unit: Literal["years", "months", "days"] = "years"
    phone: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _birth_date_or_age(self) -> "_Identity":
        if (self.date_of_birth is None) == (self.age_value is None):
            raise ValueError("Give either the date of birth or an age, not both.")
        return self


class DuplicateCheckRequest(_Identity):
    pass


class RegisterRequest(_Identity):
    sex: Sex
    hospital_no: str | None = Field(default=None, min_length=1, max_length=40)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)
    address: str | None = Field(default=None, max_length=500)
    confirm_new: bool = Field(
        default=False,
        description="True after front desk has seen the possible duplicates and this is "
        "a different person.",
    )


class UpdatePatientRequest(BaseModel):
    """Only the fields sent change. A birth date given here is a real one (not estimated)."""

    surname: str | None = Field(default=None, min_length=1, max_length=100)
    other_names: str | None = Field(default=None, min_length=1, max_length=200)
    sex: Sex | None = None
    date_of_birth: date | None = None
    hospital_no: str | None = Field(default=None, max_length=40)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=254)
    address: str | None = Field(default=None, max_length=500)


class DoctorOut(BaseModel):
    id: UUID
    name: str
    phone: str | None
    facility: str | None
    ward_or_clinic: str | None


class DoctorSearchRequest(BaseModel):
    query: str = Field(default="", max_length=100)


class AddDoctorRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    facility: str | None = Field(default=None, max_length=200)
    ward_or_clinic: str | None = Field(default=None, max_length=200)
