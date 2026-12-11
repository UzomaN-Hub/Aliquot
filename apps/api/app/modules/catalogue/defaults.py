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
requested (Stage 5). Haematology arrived in Stage 11 (decision 047).

Microbiology tests (decision 056) have no result fields: their work is staged
(microscopy, culture, identification, sensitivity) on the microbiology workbench, and
the lab's organisms and antibiotics are its own lists, loaded separately.

Accepted 2 Dec 2026 by Uzoma (medical lab scientist) as editable starting points:
every lab sets its own ranges in the catalogue editor, so these are where a lab
begins, not values it must keep.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from app.core.enums import Section
from app.modules.catalogue.models import Formula, RangeSex, ValueType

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
    value_type: ValueType = ValueType.NUMERIC
    choices: tuple[str, ...] | None = None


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

# Containers are named by what they contain, never by cap colour: the same colour
# means different additives from different makers (green can be EDTA or lithium
# heparin). Staff read the tube's label; the lab renames these to match its own tubes.
SPECIMENS: tuple[DefaultSpecimen, ...] = (
    DefaultSpecimen("SERUM", "Serum", "Plain or serum-separator (gel) tube"),
    DefaultSpecimen("FLUORIDE", "Fluoride plasma", "Fluoride oxalate tube"),
    DefaultSpecimen("EDTA", "EDTA whole blood", "EDTA tube"),
    DefaultSpecimen("URINE", "Urine (midstream)", "Sterile universal container"),
    DefaultSpecimen("STOOL", "Stool", "Sterile wide-mouth stool container"),
    DefaultSpecimen("SWAB", "Swab", "Sterile swab in transport medium"),
    DefaultSpecimen("SPUTUM", "Sputum", "Sterile wide-mouth container"),
    DefaultSpecimen("BLOODCX", "Blood for culture", "Blood culture bottle"),
)

CHEM = Section.CHEM_PATH
HAEM = Section.HAEMATOLOGY
MICRO = Section.MICROBIOLOGY
DAYS = 24 * 60  # turnaround in minutes
# Cell counts: the multiplication sign and superscripts are the units' real spelling,
# printed exactly like this on reports (our fonts have every character; tested).
PER_L_E9 = "×10⁹/L"  # noqa: RUF001
PER_L_E12 = "×10¹²/L"  # noqa: RUF001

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
    # ── Haematology (Stage 11, decision 047) ─────────────────────────────
    # Adult ranges only (18 years and over), common published intervals for adults.
    # Many healthy Nigerians have lower neutrophil counts than European intervals
    # suggest (benign ethnic neutropenia): every lab must review and set its own.
    DefaultTest(
        HAEM,
        "FBC",
        "Full blood count (FBC)",
        "EDTA",
        120,
        (
            DefaultParameter(
                "WBC",
                "White cells (WBC)",
                PER_L_E9,
                1,
                (DefaultRange("4.0", "10.0", "2.0", "30.0"),),
            ),
            DefaultParameter(
                "RBC",
                "Red cells (RBC)",
                PER_L_E12,
                2,
                (
                    DefaultRange("4.50", "5.50", sex=M),
                    DefaultRange("3.80", "4.80", sex=F),
                ),
            ),
            DefaultParameter(
                "HB",
                "Haemoglobin (Hb)",
                "g/dL",
                1,
                (
                    DefaultRange("13.0", "17.0", "7.0", "20.0", sex=M),
                    DefaultRange("12.0", "15.0", "7.0", "20.0", sex=F),
                ),
            ),
            DefaultParameter(
                "HCT",
                "Haematocrit (PCV)",
                "%",
                1,
                (
                    DefaultRange("40.0", "50.0", "20.0", "60.0", sex=M),
                    DefaultRange("36.0", "46.0", "20.0", "60.0", sex=F),
                ),
            ),
            DefaultParameter("MCV", "MCV", "fL", 0, (DefaultRange("83", "101"),)),
            DefaultParameter("MCH", "MCH", "pg", 1, (DefaultRange("27.0", "32.0"),)),
            DefaultParameter("MCHC", "MCHC", "g/dL", 1, (DefaultRange("31.5", "34.5"),)),
            DefaultParameter("RDW", "RDW-CV", "%", 1, (DefaultRange("11.6", "14.0"),)),
            DefaultParameter(
                "PLT", "Platelets", PER_L_E9, 0, (DefaultRange("150", "410", "20", "1000"),)
            ),
            DefaultParameter("NEUTP", "Neutrophils", "%", 1, (DefaultRange("40.0", "80.0"),)),
            DefaultParameter("LYMPHP", "Lymphocytes", "%", 1, (DefaultRange("20.0", "40.0"),)),
            DefaultParameter("MONOP", "Monocytes", "%", 1, (DefaultRange("2.0", "10.0"),)),
            DefaultParameter("EOSP", "Eosinophils", "%", 1, (DefaultRange("1.0", "6.0"),)),
            DefaultParameter("BASOP", "Basophils", "%", 1, (DefaultRange("0.0", "2.0"),)),
            DefaultParameter(
                "NEUT",
                "Neutrophils (absolute)",
                PER_L_E9,
                2,
                (DefaultRange("2.00", "7.00", "0.50"),),
                Formula.ABS_NEUTROPHILS,
            ),
            DefaultParameter(
                "LYMPH",
                "Lymphocytes (absolute)",
                PER_L_E9,
                2,
                (DefaultRange("1.00", "3.00"),),
                Formula.ABS_LYMPHOCYTES,
            ),
            DefaultParameter(
                "MONO",
                "Monocytes (absolute)",
                PER_L_E9,
                2,
                (DefaultRange("0.20", "1.00"),),
                Formula.ABS_MONOCYTES,
            ),
            DefaultParameter(
                "EOS",
                "Eosinophils (absolute)",
                PER_L_E9,
                2,
                (DefaultRange("0.02", "0.50"),),
                Formula.ABS_EOSINOPHILS,
            ),
            DefaultParameter(
                "BASO",
                "Basophils (absolute)",
                PER_L_E9,
                2,
                (DefaultRange("0.02", "0.10"),),
                Formula.ABS_BASOPHILS,
            ),
        ),
    ),
    DefaultTest(
        HAEM,
        "ESR",
        "Erythrocyte sedimentation rate (ESR)",
        "EDTA",
        120,
        (
            DefaultParameter(
                "ESR",
                "ESR (Westergren)",
                "mm/hr",
                0,
                (DefaultRange(high="15", sex=M), DefaultRange(high="20", sex=F)),
            ),
        ),
    ),
    DefaultTest(
        HAEM,
        "FILM",
        "Blood film comment",
        "EDTA",
        240,
        (
            DefaultParameter(
                "RBCMORPH",
                "Red cells",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=(
                    "Normocytic normochromic",
                    "Microcytic hypochromic",
                    "Macrocytic",
                    "Dimorphic",
                    "Sickle cells seen",
                    "Target cells seen",
                    "Anisopoikilocytosis",
                ),
            ),
            DefaultParameter(
                "WBCMORPH",
                "White cells",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=(
                    "Normal in number and morphology",
                    "Neutrophilia",
                    "Neutropenia",
                    "Lymphocytosis",
                    "Eosinophilia",
                    "Atypical lymphocytes seen",
                    "Blast cells seen",
                ),
            ),
            DefaultParameter(
                "PLTMORPH",
                "Platelets",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=("Adequate", "Reduced", "Increased", "Clumped"),
            ),
            DefaultParameter(
                "MP",
                "Malaria parasites",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=("Not seen", "Seen (see comment)"),
            ),
            DefaultParameter("FILMNOTE", "Comment", None, 0, value_type=ValueType.TEXT),
        ),
    ),
    DefaultTest(
        HAEM,
        "GROUP",
        "Blood group (ABO and RhD)",
        "EDTA",
        60,
        (
            DefaultParameter(
                "ABO",
                "ABO group",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=("A", "B", "AB", "O"),
            ),
            DefaultParameter(
                "RHD",
                "RhD",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=("Positive", "Negative"),
            ),
        ),
    ),
    DefaultTest(
        HAEM,
        "GENO",
        "Haemoglobin genotype",
        "EDTA",
        240,
        (
            DefaultParameter(
                "GENO",
                "Genotype",
                None,
                0,
                value_type=ValueType.CHOICE,
                choices=("AA", "AS", "AC", "SS", "SC", "CC"),
            ),
        ),
    ),
    # ── Microbiology (decision 056): staged work, no result fields ──────────
    DefaultTest(MICRO, "UMCS", "Urine microscopy, culture and sensitivity", "URINE", 3 * DAYS),
    DefaultTest(MICRO, "SMCS", "Stool microscopy, culture and sensitivity", "STOOL", 3 * DAYS),
    DefaultTest(MICRO, "WMCS", "Wound swab microscopy, culture and sensitivity", "SWAB", 3 * DAYS),
    DefaultTest(
        MICRO, "HVS", "High vaginal swab microscopy, culture and sensitivity", "SWAB", 3 * DAYS
    ),
    DefaultTest(MICRO, "THROAT", "Throat swab culture and sensitivity", "SWAB", 3 * DAYS),
    DefaultTest(MICRO, "SPMCS", "Sputum microscopy, culture and sensitivity", "SPUTUM", 3 * DAYS),
    DefaultTest(MICRO, "BCS", "Blood culture and sensitivity", "BLOODCX", 7 * DAYS),
)
