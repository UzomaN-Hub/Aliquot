"""Audit details in plain English (decision 052): sentences a lab scientist can read,
never raw data, internal ids or file fingerprints."""

from zoneinfo import ZoneInfo

from app.modules.audit.describe import describe, naira, trim

LAGOS = ZoneInfo("Africa/Lagos")


def test_a_change_reads_old_to_new_with_plain_values() -> None:
    lines = describe(
        "sample.received",
        {"status": "collected"},
        {"status": "received", "barcode": "261210-0002-CP1", "due_at": "2026-12-10T06:29:00+00:00"},
        LAGOS,
    )
    assert lines == ["Status: Collected → Received", "Due by: 10 Dec 2026, 07:29"]


def test_without_before_only_what_was_done_is_shown() -> None:
    """A Chief Scientist never sees what an entry replaced (ROLES.md)."""
    lines = describe("sample.received", None, {"status": "received"}, LAGOS)
    assert lines == ["Status: Received"]


def test_money_is_naira_from_integer_kobo() -> None:
    assert naira(150_000) == "₦1,500.00"
    assert naira(5) == "₦0.05"
    assert describe(
        "catalogue.test_updated", {"price_kobo": 352_600}, {"price_kobo": 150_000}, LAGOS
    ) == ["Price: ₦3,526.00 → ₦1,500.00"]
    assert describe(
        "request.paid", None, {"from": "awaiting", "method": "pos", "amount_kobo": 150_000}, LAGOS
    ) == ["Paid ₦1,500.00 by POS (card) (was awaiting payment)"]


def test_results_show_values_flags_and_what_they_replaced() -> None:
    entered = {
        "tests": [{"test": "FBS", "values": {"GLU": {"flag": "CL", "value": "1.9"}}, "version": 1}],
        "barcode": "261210-0002-CP1",
        "criticals": ["FBS.GLU"],
    }
    assert describe("result.entered", None, entered, LAGOS) == [
        "FBS: GLU 1.9 CL",
        "Critical values: FBS GLU",
    ]
    amended = {
        "tests": [
            {
                "test": "FBS",
                "values": {"GLU": {"flag": "CL", "value": "2.1"}},
                "version": 2,
                "replaced": {"GLU": "1.9000"},
            }
        ],
        "reason": "Re-run on a fresh aliquot.",
    }
    assert describe("result.amended", None, amended, LAGOS) == [
        "FBS (version 2): GLU 2.1 CL (was 1.9)",
        "Reason: Re-run on a fresh aliquot.",
    ]


def test_reference_ranges_read_as_ages_limits_and_criticals() -> None:
    before = {
        "ranges": [
            {
                "sex": "any",
                "age_min_days": 6570,
                "age_max_days": None,
                "low": 3.5,
                "high": 5.1,
                "critical_low": None,
                "critical_high": None,
            }
        ]
    }
    after = {
        "ranges": [
            {
                "sex": "F",
                "age_min_days": 365,
                "age_max_days": 6570,
                "low": "3.4",
                "high": "4.7",
                "critical_low": "2.8",
                "critical_high": "6.2",
            }
        ]
    }
    assert describe("catalogue.ranges_replaced", before, after, LAGOS) == [
        "Before: Any sex, 18 years and over: 3.5 to 5.1",
        "Now: Female, 1 year to under 18 years: 3.4 to 4.7; critical below 2.8 or above 6.2",
    ]


def test_ids_fingerprints_and_file_names_are_never_shown() -> None:
    lines = describe(
        "report.generated",
        None,
        {"report_id": "01a2", "version": 2, "kind": "amended", "sha256": "ab" * 32},
        LAGOS,
    ) + describe("lab.logo_changed", None, {"logo_key": "labs/x/logo.png", "bytes": 2048}, LAGOS)
    assert lines == ["Amended report, version 2"]
    generic = describe("anything.new", None, {"alert_id": "x", "link_id": "y", "level": 3}, LAGOS)
    assert generic == ["Level: 3, the Manager"]


def test_unknown_fields_still_read_as_words() -> None:
    assert describe(
        "staff.updated",
        {"roles": ["lab_scientist"]},
        {"roles": ["chief_scientist", "lab_scientist"], "some_new_field": True},
        LAGOS,
    ) == [
        "Roles: Lab Scientist → Chief Scientist, Lab Scientist",
        "Some new field: Yes",
    ]


def test_trailing_zeros_are_trimmed() -> None:
    assert trim("1.9000") == "1.9"
    assert trim("5.0") == "5"
    assert trim("100") == "100"
