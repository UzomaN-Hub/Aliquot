"""Test catalogue (PAGES 29-30, decision 028), against a real database.

Anyone signed in reads; only a Manager changes. Defaults copy in once and never
overwrite the lab's own edits. Ranges are checked for sense and overlap, and are
retired rather than deleted.
"""

from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

from app.core.ids import uuid7
from app.modules.catalogue import defaults
from app.modules.catalogue.schemas import RangeIn
from app.modules.catalogue.service import check_ranges
from app.testing import enable_sections, make_lab, make_user, session_headers

CHEM_CODES = ["EUCR", "LFT", "LIPID", "FBS", "RBS", "URIC"]
HAEM_CODES = ["FBC", "ESR", "FILM", "GROUP", "GENO"]  # decision 047
DEFAULT_CODES = CHEM_CODES + HAEM_CODES
ADULT = 6570


def _key(n: str) -> dict[str, str]:
    return {"Idempotency-Key": f"test-key-{n:0>8}"}


def _actions(db: Connection, action: str) -> int:
    query = text("SELECT count(*) FROM audit_log WHERE action = :a")
    return int(db.execute(query, {"a": action}).scalar() or 0)


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, "demo")
    enable_sections(db, lab_id, "chem_path", "haematology")
    return lab_id


@pytest.fixture
def manager(db: Connection, lab: UUID) -> dict[str, str]:
    user = make_user(db, lab, "ifeoma@demo-lab.example", roles=("manager",), sections=())
    return session_headers(db, lab, user, ("manager",))


@pytest.fixture
def front_desk(db: Connection, lab: UUID) -> dict[str, str]:
    user = make_user(db, lab, "blessing@demo-lab.example", roles=("front_desk",), sections=())
    return session_headers(db, lab, user, ("front_desk",))


def _load(client: TestClient, headers: dict[str, str], key: str = "defaults") -> Response:
    return client.post("/v1/catalogue/defaults", headers=headers | _key(key))


def _test_id(client: TestClient, headers: dict[str, str], code: str) -> str:
    tests = client.get("/v1/catalogue/tests", headers=headers).json()
    return str(next(t["id"] for t in tests if t["code"] == code))


def _param(detail: dict[str, Any], code: str) -> dict[str, Any]:
    found: dict[str, Any] = next(p for p in detail["parameters"] if p["code"] == code)
    return found


# ── The defaults themselves (a guard for anyone editing defaults.py) ─────
def test_every_default_range_is_valid_and_has_no_overlaps() -> None:
    for test in defaults.TESTS:
        for param in test.parameters:
            rows = [
                RangeIn(
                    sex=r.sex,
                    age_min_days=r.age_min_days,
                    age_max_days=r.age_max_days,
                    low=r.number(r.low),
                    high=r.number(r.high),
                    critical_low=r.number(r.critical_low),
                    critical_high=r.number(r.critical_high),
                )
                for r in param.ranges
            ]
            check_ranges(rows)  # raises on any mistake
            assert all(r.age_min_days == ADULT for r in rows), "defaults are adults only"


def test_default_codes_are_unique_and_specimens_exist() -> None:
    codes = [t.code for t in defaults.TESTS]
    assert len(codes) == len(set(codes))
    specimens = {s.code for s in defaults.SPECIMENS}
    assert all(t.specimen in specimens for t in defaults.TESTS)
    for test in defaults.TESTS:
        param_codes = [p.code for p in test.parameters]
        assert len(param_codes) == len(set(param_codes))


# ── Who may ──────────────────────────────────────────────────────────────
def test_everyone_reads_only_a_manager_changes(
    client: TestClient, manager: dict[str, str], front_desk: dict[str, str]
) -> None:
    assert client.get("/v1/catalogue/tests", headers=front_desk).json() == []
    assert _load(client, front_desk).json()["code"] == "not_allowed"
    _load(client, manager)
    test_id = _test_id(client, front_desk, "FBS")  # front desk sees prices to charge
    response = client.patch(
        f"/v1/catalogue/tests/{test_id}", json={"price_kobo": 150000}, headers=front_desk
    )
    assert response.status_code == 403


# ── Loading the defaults ─────────────────────────────────────────────────
def test_defaults_load_once_and_never_overwrite(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    first = _load(client, manager).json()
    assert first == {"added": DEFAULT_CODES, "already_there": []}

    test_id = _test_id(client, manager, "EUCR")
    client.patch(f"/v1/catalogue/tests/{test_id}", json={"tat_minutes": 120}, headers=manager)

    again = _load(client, manager, "again").json()  # a new request, not a replay
    assert again == {"added": [], "already_there": DEFAULT_CODES}
    detail = client.get(f"/v1/catalogue/tests/{test_id}", headers=manager).json()
    assert detail["tat_minutes"] == 120  # the lab's own edit is kept
    assert _actions(db, "catalogue.defaults_loaded") == 1


def test_only_the_labs_sections_are_copied(client: TestClient, db: Connection) -> None:
    lab = make_lab(db, "haem-only")
    enable_sections(db, lab, "haematology")
    user = make_user(db, lab, "m@haem-only.example", roles=("manager",), sections=())
    headers = session_headers(db, lab, user, ("manager",))
    assert _load(client, headers).json()["added"] == HAEM_CODES  # no chem path here


def test_the_copied_eucr_is_complete_and_safe(client: TestClient, manager: dict[str, str]) -> None:
    _load(client, manager)
    detail = client.get(
        f"/v1/catalogue/tests/{_test_id(client, manager, 'EUCR')}", headers=manager
    ).json()

    assert detail["price_kobo"] is None  # each lab sets its own price
    assert detail["specimen"] == "Serum"
    assert [p["code"] for p in detail["parameters"]] == [
        "NA",
        "K",
        "CL",
        "HCO3",
        "UREA",
        "CREA",
        "AGAP",
        "EGFR",
    ]
    potassium = _param(detail, "K")
    assert potassium["unit"] == "mmol/L" and potassium["decimals"] == 1
    assert potassium["ranges"] == [
        {
            "sex": "any",
            "age_min_days": ADULT,
            "age_max_days": None,
            "low": 3.5,
            "high": 5.1,
            "critical_low": 2.8,
            "critical_high": 6.2,
        }
    ]
    creatinine = _param(detail, "CREA")
    assert {r["sex"]: (r["low"], r["high"]) for r in creatinine["ranges"]} == {
        "M": (62.0, 106.0),
        "F": (44.0, 80.0),
    }
    assert _param(detail, "AGAP")["formula"] == "anion_gap"
    assert _param(detail, "EGFR")["formula"] == "egfr_ckd_epi_2021"


def test_another_labs_catalogue_is_invisible(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    _load(client, manager)
    test_id = _test_id(client, manager, "EUCR")
    other = make_lab(db, "other")
    enable_sections(db, other, "chem_path")
    them = session_headers(
        db, other, make_user(db, other, "x@other.example", roles=("manager",)), ("manager",)
    )
    assert client.get("/v1/catalogue/tests", headers=them).json() == []
    assert client.get(f"/v1/catalogue/tests/{test_id}", headers=them).status_code == 404


# ── Editing a test ───────────────────────────────────────────────────────
def test_price_tat_and_switching_off_are_audited_once(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    _load(client, manager)
    test_id = _test_id(client, manager, "FBS")
    body = {"price_kobo": 250000, "tat_minutes": 45, "active": False}

    first = client.patch(f"/v1/catalogue/tests/{test_id}", json=body, headers=manager | _key("p"))
    client.patch(f"/v1/catalogue/tests/{test_id}", json=body, headers=manager | _key("p"))

    assert first.json()["price_kobo"] == 250000
    assert first.json()["active"] is False
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'catalogue.test_updated'")
    ).one()  # exactly one: the retry was a replay
    assert entry.before == {"price_kobo": None, "tat_minutes": 60, "active": True}
    assert entry.after == body


def test_prices_are_whole_kobo_and_never_negative(
    client: TestClient, manager: dict[str, str]
) -> None:
    _load(client, manager)
    test_id = _test_id(client, manager, "FBS")
    for bad in (-1, 1.5):
        response = client.patch(
            f"/v1/catalogue/tests/{test_id}", json={"price_kobo": bad}, headers=manager
        )
        assert response.status_code == 422


# ── Reference ranges ─────────────────────────────────────────────────────
def _replace(
    client: TestClient, headers: dict[str, str], parameter_id: str, ranges: list[dict[str, object]]
) -> Response:
    return client.put(
        f"/v1/catalogue/parameters/{parameter_id}/ranges", json={"ranges": ranges}, headers=headers
    )


def _uric(client: TestClient, headers: dict[str, str]) -> str:
    _load(client, headers)
    detail = client.get(
        f"/v1/catalogue/tests/{_test_id(client, headers, 'URIC')}", headers=headers
    ).json()
    return str(_param(detail, "URIC")["id"])


def test_new_ranges_retire_the_old_ones_and_keep_them(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    parameter_id = _uric(client, manager)
    child = {"sex": "any", "age_min_days": 365, "age_max_days": ADULT, "low": 120, "high": 330}
    male = {"sex": "M", "age_min_days": ADULT, "low": 210, "high": 420}
    female = {"sex": "F", "age_min_days": ADULT, "low": 150, "high": 350}

    response = _replace(client, manager, parameter_id, [child, male, female])

    assert response.status_code == 200
    ranges = _param(response.json(), "URIC")["ranges"]
    assert len(ranges) == 3
    rows = db.execute(
        text(
            "SELECT count(*) FILTER (WHERE retired_at IS NULL), count(*) FROM reference_ranges "
            "WHERE parameter_id = :p"
        ),
        {"p": parameter_id},
    ).one()
    assert tuple(rows) == (3, 5)  # 2 defaults retired and kept, 3 in use
    entry = db.execute(
        text("SELECT before FROM audit_log WHERE action = 'catalogue.ranges_replaced'")
    ).one()
    assert len(entry.before["ranges"]) == 2


@pytest.mark.parametrize(
    "ranges",
    [
        [{"low": 5, "high": 3}],  # low above high
        [{"low": 3.5, "high": 5.1, "critical_low": 3.6}],  # critical inside the normal range
        [{"low": 3.5, "high": 5.1, "critical_high": 5.0}],
        [{"sex": "any"}],  # no limits at all
        [{"age_min_days": 100, "age_max_days": 50, "low": 1}],  # band ends before it starts
        [{"sex": "M", "low": 1}, {"sex": "any", "low": 2}],  # who does a man get?
        [{"age_min_days": 0, "age_max_days": 400, "low": 1}, {"age_min_days": 365, "low": 2}],
    ],
)
def test_ranges_that_make_no_sense_or_overlap_are_refused(
    client: TestClient, manager: dict[str, str], ranges: list[dict[str, object]]
) -> None:
    response = _replace(client, manager, _uric(client, manager), ranges)
    assert response.status_code == 422
    assert response.json()["code"] == "ranges_invalid"


def test_the_database_also_refuses_a_critical_inside_normal(
    db: Connection, lab: UUID, client: TestClient, manager: dict[str, str]
) -> None:
    parameter_id = _uric(client, manager)
    with pytest.raises(IntegrityError, match="critical_low_below"):
        db.execute(
            text(
                "INSERT INTO reference_ranges (id, lab_id, parameter_id, low, high, critical_low) "
                "VALUES (:id, :lab, :p, 3.5, 5.1, 4.0)"
            ),
            {"id": uuid7(), "lab": lab, "p": parameter_id},
        )


def test_parameter_unit_and_decimals_change_with_audit(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    parameter_id = _uric(client, manager)
    response = client.patch(
        f"/v1/catalogue/parameters/{parameter_id}",
        json={"unit": "mmol/L", "decimals": 2},
        headers=manager,
    )
    uric = _param(response.json(), "URIC")
    assert (uric["unit"], uric["decimals"]) == ("mmol/L", 2)
    assert _actions(db, "catalogue.parameter_updated") == 1


def test_numbers_keep_their_precision(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    parameter_id = _uric(client, manager)
    _replace(client, manager, parameter_id, [{"low": "0.1234", "high": "0.5"}])
    low = db.execute(
        text("SELECT low FROM reference_ranges WHERE parameter_id = :p AND retired_at IS NULL"),
        {"p": parameter_id},
    ).scalar()
    assert low == Decimal("0.1234")


# ── Labs add their own tests (decision 032) ──────────────────────────────
FBC = {
    "section": "haematology",
    "code": "fbc",
    "name": "Full blood count",
    "new_specimen": {"name": "Whole blood", "container": "EDTA (purple top)"},
    "tat_minutes": 120,
    "price_kobo": 500000,
    "parameters": [
        {"code": "hb", "name": "Haemoglobin", "unit": "g/dL", "decimals": 1},
        {"code": "WBC", "name": "White cells", "unit": "x10^9/L", "decimals": 1},
    ],
}


def test_a_manager_adds_a_test_in_any_section_the_lab_runs(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    response = client.post("/v1/catalogue/tests", json=FBC, headers=manager | _key("fbc"))

    assert response.status_code == 200
    body = response.json()
    assert (body["code"], body["section"], body["specimen"]) == (
        "FBC",
        "haematology",
        "Whole blood",
    )
    assert [p["code"] for p in body["parameters"]] == ["HB", "WBC"]  # capitals
    assert body["parameters"][0]["ranges"] == []  # set next, in the editor
    assert _actions(db, "catalogue.test_added") == 1
    specimens = client.get("/v1/catalogue/specimens", headers=manager).json()
    assert {s["code"] for s in specimens} == {"WHOLE_BLOOD"}


def test_choice_fields_list_their_answers(client: TestClient, manager: dict[str, str]) -> None:
    group = {
        "section": "haematology",
        "code": "BGRP",
        "name": "Blood group",
        "new_specimen": {"name": "Whole blood", "container": "EDTA"},
        "tat_minutes": 60,
        "parameters": [
            {
                "code": "ABO",
                "name": "Blood group",
                "value_type": "choice",
                "choices": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
                "unit": "ignored",
            },
        ],
    }
    body = client.post("/v1/catalogue/tests", json=group, headers=manager).json()
    field = body["parameters"][0]
    assert field["value_type"] == "choice"
    assert field["choices"][-1] == "O-"
    assert field["unit"] is None  # units belong to numbers only


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"section": "microbiology"}, "section_off"),  # not switched on in this lab
        ({"parameters": []}, "validation_error"),
        (
            {"parameters": [{"code": "A", "name": "A"}, {"code": "a", "name": "B"}]},
            "validation_error",
        ),
        ({"specimen_type_id": "01936f3e-0000-7000-8000-00000000dead"}, "validation_error"),  # both
        (
            {
                "parameters": [
                    {"code": "X", "name": "X", "value_type": "choice", "choices": ["only"]}
                ]
            },
            "validation_error",
        ),
    ],
)
def test_adding_a_test_refuses_what_makes_no_sense(
    client: TestClient, manager: dict[str, str], change: dict[str, object], code: str
) -> None:
    response = client.post("/v1/catalogue/tests", json=FBC | change, headers=manager)
    assert response.status_code in (409, 422)
    assert response.json()["code"] == code


def test_codes_are_unique_in_a_lab(client: TestClient, manager: dict[str, str]) -> None:
    _load(client, manager)
    response = client.post(
        "/v1/catalogue/tests", json=FBC | {"code": "eucr", "section": "chem_path"}, headers=manager
    )
    assert response.json()["code"] == "code_taken"


def test_only_a_manager_adds_tests(
    client: TestClient, manager: dict[str, str], front_desk: dict[str, str]
) -> None:
    assert client.post("/v1/catalogue/tests", json=FBC, headers=front_desk).status_code == 403


def test_a_result_field_can_be_added_to_any_test(
    client: TestClient, db: Connection, manager: dict[str, str]
) -> None:
    _load(client, manager)
    test_id = _test_id(client, manager, "LFT")
    url = f"/v1/catalogue/tests/{test_id}/parameters"

    added = client.post(url, json={"code": "ldh", "name": "LDH", "unit": "U/L"}, headers=manager)
    again = client.post(url, json={"code": "LDH", "name": "LDH again"}, headers=manager)

    assert [p["code"] for p in added.json()["parameters"]][-1] == "LDH"
    assert again.json()["code"] == "code_taken"
    assert _actions(db, "catalogue.parameter_added") == 1


def test_an_added_test_can_be_requested_once_priced(
    client: TestClient, db: Connection, lab: UUID, manager: dict[str, str]
) -> None:
    fbc = client.post("/v1/catalogue/tests", json=FBC, headers=manager).json()
    desk_user = make_user(db, lab, "desk@demo-lab.example", roles=("front_desk",), sections=())
    desk = session_headers(db, lab, desk_user, ("front_desk",))
    patient = client.post(
        "/v1/patients",
        json={"surname": "Bello", "other_names": "Musa", "sex": "M", "date_of_birth": "1980-01-01"},
        headers=desk,
    ).json()
    made = client.post(
        "/v1/requests", json={"patient_id": patient["id"], "test_ids": [fbc["id"]]}, headers=desk
    )
    assert made.json()["amount_kobo"] == 500000


# ── Containers named by what they are, renamed by the lab (decision 048) ──
def test_default_containers_never_name_a_cap_colour() -> None:
    colours = ("red", "yellow", "grey", "gray", "purple", "lavender", "green", "blue", "top")
    for specimen in defaults.SPECIMENS:
        words = specimen.container.lower().replace("(", " ").replace(")", " ").split()
        assert not set(words) & set(colours), specimen.container


def test_the_manager_renames_a_specimen_and_its_container(
    client: TestClient, db: Connection, manager: dict[str, str], front_desk: dict[str, str]
) -> None:
    _load(client, manager)
    edta = next(
        s
        for s in client.get("/v1/catalogue/specimens", headers=manager).json()
        if s["code"] == "EDTA"
    )
    path = f"/v1/catalogue/specimens/{edta['id']}"
    body = {"container": "K2 EDTA tube, 4 mL"}

    assert client.patch(path, json=body, headers=front_desk).status_code == 403
    renamed = client.patch(path, json=body, headers=manager | _key("rename"))

    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["container"] == "K2 EDTA tube, 4 mL"
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'catalogue.specimen_updated'")
    ).one()
    assert entry.before == {"container": "EDTA tube"}
    assert entry.after == {"container": "K2 EDTA tube, 4 mL"}
