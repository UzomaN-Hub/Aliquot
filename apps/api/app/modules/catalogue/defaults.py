"""Aliquot's default catalogue (FLOWS.md §2.4, decision 028).

A lab copies this once, then edits its own copy: prices, turnaround times and ranges
are the lab's to set. These are STARTING POINTS for adults (18 years and over), in SI
units, from commonly used adult reference intervals. Every lab must check them
against its own analysers, methods and population before reporting patients.

Ranges cover adults only, on purpose. Applying adult limits to a child (creatinine,
ALP) would flag normal children as abnormal. Until a lab adds paediatric ranges, a
child's result gets no automatic flag (and the result screen will say so), which is
safer than a wrong one.

Prices are not set: each lab enters its own, and a test without a price can't be
requested (Stage 5). Haematology and Microbiology defaults arrive in their stages.

Accepted 2 Dec 2026 by Uzoma (medical lab scientist) as editable starting points:
every lab sets its own ranges in the catalogue editor, so these are where a lab
begins, not values it must keep.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from app.core.enums import Section
from app.modules.catalogue.models import Formula, RangeSex

ADULT_FROM_DAYS = 18 * 365  # 6570 days: "18 years and over"


@dataclass(frozen=True)
class DefaultRange:
    low: str | None = None
    high: str | None = None
    critical_low: str | None = None
    critical_high: str | None = None
    sex: RangeSex = RangeSex.ANY
    age_min_days: int = ADULT_FROM_DAYS
    age_max_days: int | None = None

    def number(self, value: str | None) -> Decimal | None:
        return Decimal(value) if value is not None else None


@dataclass(frozen=True)
class DefaultParameter:
    code: str
    name: str
    unit: str | None
    decimals: int
    ranges: tuple[DefaultRange, ...] = ()
    formula: Formula | None = None


@dataclass(frozen=True)
class DefaultSpecimen:
    code: str
    name: str
    container: str


@dataclass(frozen=True)
class DefaultTest:
    section: Section
    code: str
    name: str
    specimen: str  # a DefaultSpecimen code
    tat_minutes: int
    parameters: tuple[DefaultParameter, ...] = field(default_factory=tuple)


M, F = RangeSex.MALE, RangeSex.FEMALE

SPECIMENS: tuple[DefaultSpecimen, ...] = (
    DefaultSpecimen("SERUM", "Serum", "Plain or gel tube (red or yellow top)"),
    DefaultSpecimen("FLUORIDE", "Fluoride plasma", "Fluoride oxalate tube (grey top)"),
)

CHEM = Section.CHEM_PATH

TESTS: tuple[DefaultTest, ...] = (
    DefaultTest(
        CHEM,
        "EUCR",
        "Electrolytes, urea and creatinine (E/U/Cr)",
        "SERUM",
        240,
        (
            DefaultParameter(
                "NA", "Sodium", "mmol/L", 0, (DefaultRange("135", "145", "120", "160"),)
            ),
            DefaultParameter(
                "K", "Potassium", "mmol/L", 1, (DefaultRange("3.5", "5.1", "2.8", "6.2"),)
            ),
            DefaultParameter("CL", "Chloride", "mmol/L", 0, (DefaultRange("98", "107"),)),
            DefaultParameter(
                "HCO3", "Bicarbonate", "mmol/L", 0, (DefaultRange("22", "29", "10", "40"),)
            ),
            DefaultParameter("UREA", "Urea", "mmol/L", 1, (DefaultRange("2.5", "7.8"),)),
            DefaultParameter(
                "CREA",
                "Creatinine",
                "µmol/L",
                0,
                (DefaultRange("62", "106", sex=M), DefaultRange("44", "80", sex=F)),
            ),
            DefaultParameter(
                "AGAP",
                "Anion gap",
                "mmol/L",
                0,
                (DefaultRange("8", "16"),),
                Formula.ANION_GAP,
            ),
            DefaultParameter(
                "EGFR",
                "eGFR (CKD-EPI 2021)",
                "mL/min/1.73 m²",
                0,
                (DefaultRange(low="90"),),
                Formula.EGFR_CKD_EPI_2021,
            ),
        ),
    ),
    DefaultTest(
        CHEM,
        "LFT",
        "Liver function tests (LFT)",
        "SERUM",
        240,
        (
            DefaultParameter("TBIL", "Total bilirubin", "µmol/L", 0, (DefaultRange(high="21"),)),
            DefaultParameter(
                "DBIL", "Conjugated bilirubin", "µmol/L", 0, (DefaultRange(high="5"),)
            ),
            DefaultParameter(
                "ALT",
                "ALT",
                "U/L",
                0,
                (DefaultRange(high="41", sex=M), DefaultRange(high="33", sex=F)),
            ),
            DefaultParameter(
                "AST",
                "AST",
                "U/L",
                0,
                (DefaultRange(high="40", sex=M), DefaultRange(high="32", sex=F)),
            ),
            DefaultParameter("ALP", "Alkaline phosphatase", "U/L", 0, (DefaultRange("30", "130"),)),
            DefaultParameter(
                "GGT",
                "Gamma-GT",
                "U/L",
                0,
                (DefaultRange("10", "71", sex=M), DefaultRange("6", "42", sex=F)),
            ),
            DefaultParameter("TP", "Total protein", "g/L", 0, (DefaultRange("64", "83"),)),
            DefaultParameter("ALB", "Albumin", "g/L", 0, (DefaultRange("35", "52"),)),
        ),
    ),
    DefaultTest(
        CHEM,
        "LIPID",
        "Lipid profile",
        "SERUM",
        240,
        (
            DefaultParameter("CHOL", "Total cholesterol", "mmol/L", 2, (DefaultRange(high="5.2"),)),
            DefaultParameter("TG", "Triglycerides", "mmol/L", 2, (DefaultRange(high="1.7"),)),
            DefaultParameter(
                "HDL",
                "HDL cholesterol",
                "mmol/L",
                2,
                (DefaultRange(low="1.0", sex=M), DefaultRange(low="1.2", sex=F)),
            ),
            DefaultParameter(
                "LDL",
                "LDL cholesterol (calculated)",
                "mmol/L",
                2,
                (DefaultRange(high="3.3"),),
                Formula.LDL_FRIEDEWALD,
            ),
        ),
    ),
    DefaultTest(
        CHEM,
        "FBS",
        "Fasting blood sugar (FBS)",
        "FLUORIDE",
        60,
        (
            DefaultParameter(
                "GLU",
                "Glucose (fasting)",
                "mmol/L",
                1,
                (DefaultRange("3.9", "5.5", "2.5", "25.0"),),
            ),
        ),
    ),
    DefaultTest(
        CHEM,
        "RBS",
        "Random blood sugar (RBS)",
        "FLUORIDE",
        60,
        (
            DefaultParameter(
                "GLU", "Glucose (random)", "mmol/L", 1, (DefaultRange("3.9", "7.8", "2.5", "25.0"),)
            ),
        ),
    ),
    DefaultTest(
        CHEM,
        "URIC",
        "Uric acid",
        "SERUM",
        240,
        (
            DefaultParameter(
                "URIC",
                "Uric acid",
                "µmol/L",
                0,
                (DefaultRange("202", "416", sex=M), DefaultRange("142", "339", sex=F)),
            ),
        ),
    ),
)
