"""The clinical rules, against numbers worked by hand (decision 037). If one of these
fails, a patient's report would be wrong: never loosen a test to make it pass."""

from decimal import Decimal

import pytest

from app.modules.results.clinical import (
    Flag,
    Range,
    anion_gap,
    egfr_ckd_epi_2021,
    flag,
    ldl_friedewald,
    pick_range,
    rounded,
)

D = Decimal
ADULT = 18 * 365
POTASSIUM = Range("any", ADULT, None, D("3.5"), D("5.1"), D("2.8"), D("6.2"))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2.7", Flag.CRITICAL_LOW),
        ("2.8", Flag.CRITICAL_LOW),  # on the critical limit is critical
        ("2.9", Flag.LOW),
        ("3.4", Flag.LOW),
        ("3.5", Flag.NORMAL),  # on the normal limit is normal
        ("4.2", Flag.NORMAL),
        ("5.1", Flag.NORMAL),
        ("5.2", Flag.HIGH),
        ("6.1", Flag.HIGH),
        ("6.2", Flag.CRITICAL_HIGH),
        ("7.0", Flag.CRITICAL_HIGH),
    ],
)
def test_potassium_flags(value: str, expected: Flag) -> None:
    assert flag(D(value), POTASSIUM) is expected


def test_one_sided_ranges() -> None:
    upper_only = Range("any", ADULT, None, None, D("21"), None, None)  # bilirubin
    assert flag(D("21"), upper_only) is Flag.NORMAL
    assert flag(D("22"), upper_only) is Flag.HIGH
    assert flag(D("0"), upper_only) is Flag.NORMAL
    lower_only = Range("any", ADULT, None, D("90"), None, None, None)  # eGFR
    assert flag(D("89"), lower_only) is Flag.LOW
    assert flag(D("120"), lower_only) is Flag.NORMAL


def test_no_range_means_no_flag_never_a_guess() -> None:
    assert flag(D("500"), None) is None


def test_range_by_sex_and_age() -> None:
    male = Range("M", ADULT, None, D("62"), D("106"), None, None)
    female = Range("F", ADULT, None, D("44"), D("80"), None, None)
    child = Range("any", 0, ADULT, D("20"), D("60"), None, None)
    ranges = [male, female, child]
    assert pick_range(ranges, "M", ADULT + 100) is male
    assert pick_range(ranges, "F", ADULT) is female  # 18th birthday: adult
    assert pick_range(ranges, "F", ADULT - 1) is child  # the day before: child band
    assert pick_range([male, female], "M", 3650) is None  # a 10-year-old, adult-only ranges


def test_sex_specific_beats_any_if_both_ever_match() -> None:
    general = Range("any", 0, None, D("1"), D("2"), None, None)
    specific = Range("F", 0, None, D("3"), D("4"), None, None)
    assert pick_range([general, specific], "F", 9000) is specific


def test_rounding_is_half_up() -> None:
    assert rounded(D("4.25"), 1) == D("4.3")
    assert rounded(D("4.249"), 1) == D("4.2")
    assert rounded(D("139.5"), 0) == D("140")


def test_anion_gap() -> None:
    values = {"NA": D("140"), "CL": D("104"), "HCO3": D("24")}
    assert anion_gap(values).value == D("12")
    assert anion_gap({"NA": D("140")}).value is None


@pytest.mark.parametrize(
    ("creatinine_umol", "sex", "age", "expected"),
    [
        # Worked by hand from the published equation:
        # 142 x min(Scr/k, 1)^a x max(Scr/k, 1)^-1.200 x 0.9938^age (x 1.012 if female)
        # 0.80 mg/dL, F 50: 142 x 1 x 0.8519 x 0.7327 x 1.012 = 89.7
        ("70.72", "F", 50, 90),
        # 1.00 mg/dL, M 60: 142 x 1 x 0.8812 x 0.6886 = 86.2
        ("88.4", "M", 60, 86),
        # 2.00 mg/dL, M 70: 142 x 1 x 0.3836 x 0.6470 = 35.2
        ("176.8", "M", 70, 35),
        # 0.60 mg/dL, F 30: 142 x 1.0378 x 1 x 0.8298 x 1.012 = 123.8
        ("53.04", "F", 30, 124),
    ],
)
def test_egfr_ckd_epi_2021(creatinine_umol: str, sex: str, age: int, expected: int) -> None:
    result = egfr_ckd_epi_2021({"CREA": D(creatinine_umol)}, sex, age)
    assert result.value is not None
    assert rounded(result.value, 0) == expected


def test_egfr_not_for_children() -> None:
    result = egfr_ckd_epi_2021({"CREA": D("40")}, "M", 12)
    assert result.value is None
    assert result.note is not None
    assert "adults only" in result.note


def test_ldl_friedewald() -> None:
    values = {"CHOL": D("5.20"), "HDL": D("1.30"), "TG": D("1.10")}
    result = ldl_friedewald(values)
    assert result.value is not None
    assert rounded(result.value, 2) == D("3.40")  # 5.20 - 1.30 - 0.50


def test_ldl_not_calculated_when_triglycerides_are_high() -> None:
    result = ldl_friedewald({"CHOL": D("7"), "HDL": D("1"), "TG": D("4.6")})
    assert result.value is None
    assert result.note is not None
    assert "4.5" in result.note
