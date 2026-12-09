"""The clinical rules for a result, with no database and no web: easy to read, easy to
test against hand-worked numbers (decision 037).

- Which reference range applies to this patient.
- Which flag a value gets: N, H, L, CH or CL.
- The three calculated values (SCOPE.md): anion gap, eGFR (CKD-EPI 2021), LDL
  (Friedewald).

Exact decimals everywhere (never floats): 5.1 must compare as 5.1, not
5.0999999999999996.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum


class Flag(StrEnum):
    NORMAL = "N"
    HIGH = "H"
    LOW = "L"
    CRITICAL_HIGH = "CH"
    CRITICAL_LOW = "CL"


@dataclass(frozen=True)
class Range:
    sex: str  # "M", "F" or "any"
    age_min_days: int
    age_max_days: int | None  # up to, not including (decision 028)
    low: Decimal | None
    high: Decimal | None
    critical_low: Decimal | None
    critical_high: Decimal | None


NO_RANGE_NOTE = "No reference range for this patient's age and sex. Not flagged."


def pick_range(ranges: list[Range], sex: str, age_days: int) -> Range | None:
    """The one range that applies, or None. The catalogue refuses overlapping ranges,
    so at most one can match; a sex-specific one is preferred if ever both did."""
    matches = [
        r
        for r in ranges
        if r.sex in (sex, "any")
        and r.age_min_days <= age_days
        and (r.age_max_days is None or age_days < r.age_max_days)
    ]
    matches.sort(key=lambda r: r.sex == "any")
    return matches[0] if matches else None


def flag(value: Decimal, applies: Range | None) -> Flag | None:
    """Critical limits are inclusive (at or beyond them is critical); normal limits
    are exclusive (exactly on the limit is still normal). No range: no flag, never a
    guess."""
    if applies is None:
        return None
    if applies.critical_low is not None and value <= applies.critical_low:
        return Flag.CRITICAL_LOW
    if applies.critical_high is not None and value >= applies.critical_high:
        return Flag.CRITICAL_HIGH
    if applies.low is not None and value < applies.low:
        return Flag.LOW
    if applies.high is not None and value > applies.high:
        return Flag.HIGH
    return Flag.NORMAL


def rounded(value: Decimal, decimals: int) -> Decimal:
    """Round half up to the parameter's decimals: 4.25 → 4.3 at one decimal."""
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


# ── Calculated values ───────────────────────────────────────────────────────
# Each returns (value, None) or (None, why not). Inputs are by parameter code within
# the same test, so a calculation never reaches into another test or another patient.


@dataclass(frozen=True)
class Calculated:
    value: Decimal | None
    note: str | None


def anion_gap(values: dict[str, Decimal]) -> Calculated:
    """Na - (Cl + HCO3), mmol/L."""
    needed = ("NA", "CL", "HCO3")
    if any(code not in values for code in needed):
        return Calculated(None, "Needs sodium, chloride and bicarbonate.")
    return Calculated(values["NA"] - (values["CL"] + values["HCO3"]), None)


ADULT_YEARS = 18


def egfr_ckd_epi_2021(values: dict[str, Decimal], sex: str, age_years: int) -> Calculated:
    """CKD-EPI 2021 (race-free), from creatinine in µmol/L. Adults only: the equation
    isn't valid for children (they need a paediatric equation)."""
    if "CREA" not in values:
        return Calculated(None, "Needs creatinine.")
    if age_years < ADULT_YEARS:
        return Calculated(None, "Not calculated: eGFR (CKD-EPI) is for adults only.")
    if sex not in ("M", "F"):
        return Calculated(None, "Needs the patient's sex.")
    scr = float(values["CREA"]) / 88.4  # µmol/L → mg/dL
    if scr <= 0:
        return Calculated(None, "Creatinine must be above zero.")
    kappa, alpha, factor = (0.7, -0.241, 1.012) if sex == "F" else (0.9, -0.302, 1.0)
    ratio = scr / kappa
    egfr = 142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.200 * 0.9938**age_years * factor
    return Calculated(Decimal(repr(egfr)), None)


FRIEDEWALD_TG_LIMIT = Decimal("4.5")  # mmol/L; above this the estimate is unreliable


def ldl_friedewald(values: dict[str, Decimal]) -> Calculated:
    """Total cholesterol - HDL - TG/2.2, all mmol/L."""
    needed = ("CHOL", "HDL", "TG")
    if any(code not in values for code in needed):
        return Calculated(None, "Needs total cholesterol, HDL and triglycerides.")
    if values["TG"] > FRIEDEWALD_TG_LIMIT:
        return Calculated(
            None, "Not calculated: triglycerides above 4.5 mmol/L. Measure LDL directly."
        )
    return Calculated(values["CHOL"] - values["HDL"] - values["TG"] / Decimal("2.2"), None)


# Haematology (decision 047): each absolute count from the WBC and its percentage.
ABSOLUTE_FROM: dict[str, tuple[str, str]] = {
    "abs_neutrophils": ("NEUTP", "neutrophil"),
    "abs_lymphocytes": ("LYMPHP", "lymphocyte"),
    "abs_monocytes": ("MONOP", "monocyte"),
    "abs_eosinophils": ("EOSP", "eosinophil"),
    "abs_basophils": ("BASOP", "basophil"),
}
DIFFERENTIAL = ("NEUTP", "LYMPHP", "MONOP", "EOSP", "BASOP")
DIFFERENTIAL_TOLERANCE = Decimal("1.0")  # each % is rounded to 0.1, so allow 99 to 101


def absolute_count(formula: str, values: dict[str, Decimal]) -> Calculated:
    percent_code, cell = ABSOLUTE_FROM[formula]
    if "WBC" not in values or percent_code not in values:
        return Calculated(None, f"Needs the WBC and the {cell} percentage.")
    return Calculated(values["WBC"] * values[percent_code] / Decimal(100), None)


def differential_problem(values: dict[str, Decimal]) -> str | None:
    """The five percentages describe the same 100 cells: when all are given they must
    add up to 100 (within rounding). Partly entered is fine; it's checked once complete."""
    if not all(code in values for code in DIFFERENTIAL):
        return None
    total = sum((values[code] for code in DIFFERENTIAL), Decimal(0))
    if abs(total - 100) > DIFFERENTIAL_TOLERANCE:
        return f"The differential adds up to {total.normalize():f}%. It must total 100%."
    return None


def calculate(formula: str, values: dict[str, Decimal], sex: str, age_years: int) -> Calculated:
    if formula in ABSOLUTE_FROM:
        return absolute_count(formula, values)
    if formula == "anion_gap":
        return anion_gap(values)
    if formula == "egfr_ckd_epi_2021":
        return egfr_ckd_epi_2021(values, sex, age_years)
    if formula == "ldl_friedewald":
        return ldl_friedewald(values)
    return Calculated(None, "Unknown calculation.")
