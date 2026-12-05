"""Result entry against a real database (PAGES 21, FLOWS §4.3, decision 037): the
server rounds, picks the patient's range, flags and calculates; every save is a new
version; stored values can't be edited even by hand-written SQL.
"""

from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError

from app.testing import enable_sections, make_lab, make_user, session_headers


def _as(db: Connection, lab: UUID, role: str, email: str, *sections: str) -> dict[str, str]:
    return session_headers(
        db, lab, make_user(db, lab, email, roles=(role,), sections=sections), (role,), sections
    )


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, "demo")
    enable_sections(db, lab_id, "chem_path", "haematology")
    return lab_id


@pytest.fixture
def people(db: Connection, lab: UUID) -> dict[str, dict[str, str]]:
    return {
        "manager": _as(db, lab, "manager", "ifeoma@demo-lab.example"),
        "desk": _as(db, lab, "front_desk", "blessing@demo-lab.example"),
        "chem": _as(db, lab, "lab_scientist", "tunde@demo-lab.example", "chem_path"),
        "haem": _as(db, lab, "lab_scientist", "musa@demo-lab.example", "haematology"),
    }


@pytest.fixture
def catalogue(client: TestClient, people: dict[str, dict[str, str]]) -> dict[str, Any]:
    manager = people["manager"]
    client.post("/v1/catalogue/defaults", headers=manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    for code in ("EUCR", "LIPID", "FBS"):
        client.patch(
            f"/v1/catalogue/tests/{tests[code]['id']}", json={"price_kobo": 1000}, headers=manager
        )
    return tests


def _sample(
    client: TestClient,
    people: dict[str, dict[str, str]],
    catalogue: dict[str, Any],
    code: str,
    *,
    sex: str = "M",
    dob: str = "1966-03-10",
    receive: bool = True,
) -> str:
    desk = people["desk"]
    body = {
        "surname": "Eze",
        "other_names": "Obi",
        "sex": sex,
        "date_of_birth": dob,
        "confirm_new": True,  # tests register look-alikes on purpose
    }
    patient = client.post("/v1/patients", json=body, headers=desk).json()["id"]
    made = client.post(
        "/v1/requests",
        json={"patient_id": patient, "test_ids": [catalogue[code]["id"]]},
        headers=desk,
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = str(made["containers"][0]["id"])
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)
    if receive:
        client.post(f"/v1/samples/{sample_id}/receive", headers=people["chem"])
    return sample_id


def _params(sheet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {p["code"]: p for t in sheet["tests"] for p in t["parameters"]}


def _save(
    client: TestClient,
    headers: dict[str, str],
    sample_id: str,
    sheet: dict[str, Any],
    values: dict[str, str],
) -> Any:
    test = sheet["tests"][0]
    ids = {p["code"]: p["id"] for p in test["parameters"]}
    body = {
        "tests": [
            {
                "test_id": test["id"],
                "values": [{"parameter_id": ids[c], "value": v} for c, v in values.items()],
            }
        ]
    }
    return client.put(f"/v1/results/sample/{sample_id}", json=body, headers=headers)


EUCR_VALUES = {"NA": "140", "K": "6.53", "CL": "104", "HCO3": "24", "UREA": "5", "CREA": "88"}


def test_eucr_is_rounded_flagged_and_calculated_by_the_server(
    client: TestClient,
    db: Connection,
    people: dict[str, dict[str, str]],
    catalogue: dict[str, Any],
) -> None:
    sample_id = _sample(client, people, catalogue, "EUCR")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    before = _params(sheet)
    assert before["CREA"]["range"]["low"] == 62  # the male range was chosen
    assert sheet["can_edit"] is True

    saved = _save(client, chem, sample_id, sheet, EUCR_VALUES)

    assert saved.status_code == 200, saved.text
    params = _params(saved.json())
    assert params["K"]["current"]["value"] == "6.5"  # rounded to 1 decimal
    assert params["K"]["current"]["flag"] == "CH"  # 6.5 >= 6.2
    assert params["NA"]["current"]["flag"] == "N"
    assert params["AGAP"]["current"]["value"] == "12"  # 140 - (104 + 24)
    # CKD-EPI 2021, male, 60 on collection, creatinine 88 umol/L = 0.9955 mg/dL:
    # 142 x (0.9955/0.9)^-1.200 x 0.9938^60 = 142 x 0.8860 x 0.6886 = 86.6
    assert params["EGFR"]["current"]["value"] == "87"
    assert saved.json()["status"] == "resulted"
    assert saved.json()["tests"][0]["status"] == "entered"

    snapshot = db.execute(
        text("SELECT unit, ref_low, ref_high, crit_high FROM results WHERE parameter_code='K'")
    ).one()
    assert (snapshot.unit, float(snapshot.ref_high), float(snapshot.crit_high)) == (
        "mmol/L",
        5.1,
        6.2,
    )
    audit = db.execute(text("SELECT after FROM audit_log WHERE action = 'result.entered'")).one()
    assert audit.after["criticals"] == ["EUCR.K"]

    # Resulted samples leave the bench for verification (Stage 8).
    worklist = client.get(
        "/v1/samples/worklist", params={"section": "chem_path"}, headers=chem
    ).json()
    assert worklist["items"] == []


def test_partial_entry_keeps_the_sample_in_progress(
    client: TestClient, people: dict[str, dict[str, str]], catalogue: dict[str, Any]
) -> None:
    sample_id = _sample(client, people, catalogue, "EUCR")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()

    partial = _save(client, chem, sample_id, sheet, {"NA": "140", "K": "4.2"}).json()

    assert partial["status"] == "in_progress"
    assert partial["tests"][0]["status"] == "pending"
    params = _params(partial)
    assert params["AGAP"]["current"] is None
    assert params["AGAP"]["calc_note"] == "Needs sodium, chloride and bicarbonate."
    worklist = client.get(
        "/v1/samples/worklist", params={"section": "chem_path"}, headers=chem
    ).json()
    assert [i["status"] for i in worklist["items"]] == ["in_progress"]


def test_a_correction_is_a_new_version_and_the_old_value_stays(
    client: TestClient,
    db: Connection,
    people: dict[str, dict[str, str]],
    catalogue: dict[str, Any],
) -> None:
    sample_id = _sample(client, people, catalogue, "EUCR")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    _save(client, chem, sample_id, sheet, EUCR_VALUES)

    fixed = _save(client, chem, sample_id, sheet, {"K": "4.3"}).json()

    assert _params(fixed)["K"]["current"] == {
        "value": "4.3",
        "flag": "N",
        "version": 2,
        "entered_at": _params(fixed)["K"]["current"]["entered_at"],
    }
    history = db.execute(
        text(
            "SELECT value_numeric, flag, is_current FROM results "
            "WHERE parameter_code = 'K' ORDER BY version"
        )
    ).all()
    assert [(float(r.value_numeric), r.flag, r.is_current) for r in history] == [
        (6.5, "CH", False),
        (4.3, "N", True),
    ]
    # Unchanged values didn't get a new version.
    na_rows = db.execute(text("SELECT count(*) FROM results WHERE parameter_code = 'NA'"))
    assert na_rows.scalar() == 1


def test_the_app_role_cannot_edit_a_stored_value(
    client: TestClient,
    app_db: Connection,
    people: dict[str, dict[str, str]],
    catalogue: dict[str, Any],
) -> None:
    sample_id = _sample(client, people, catalogue, "EUCR")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    _save(client, chem, sample_id, sheet, EUCR_VALUES)

    # As the API's own database role: the grant allows only the "current" marker.
    with pytest.raises(ProgrammingError, match="permission denied"):
        app_db.execute(text("UPDATE results SET value_numeric = 4.0 WHERE parameter_code = 'K'"))
    app_db.rollback()


def test_a_child_gets_no_adult_flag_and_no_egfr(
    client: TestClient, people: dict[str, dict[str, str]], catalogue: dict[str, Any]
) -> None:
    sample_id = _sample(client, people, catalogue, "EUCR", dob="2016-06-01")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    assert _params(sheet)["CREA"]["range"] is None
    assert "No reference range" in _params(sheet)["CREA"]["range_note"]

    params = _params(_save(client, chem, sample_id, sheet, EUCR_VALUES).json())

    assert params["CREA"]["current"]["flag"] is None  # never a guess
    assert params["EGFR"]["current"] is None
    assert "adults only" in params["EGFR"]["calc_note"]


def test_ldl_is_not_calculated_above_the_friedewald_limit(
    client: TestClient, people: dict[str, dict[str, str]], catalogue: dict[str, Any]
) -> None:
    sample_id = _sample(client, people, catalogue, "LIPID", sex="F")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()

    high_tg = {"CHOL": "6.1", "TG": "5.0", "HDL": "1.1"}
    params = _params(_save(client, chem, sample_id, sheet, high_tg).json())
    assert params["LDL"]["current"] is None
    assert "4.5" in params["LDL"]["calc_note"]
    assert params["TG"]["current"]["flag"] == "H"

    params = _params(_save(client, chem, sample_id, sheet, {"TG": "1.1"}).json())
    assert params["LDL"]["current"]["value"] == "4.50"  # 6.1 - 1.1 - 0.5


def test_bad_values_are_refused_with_the_field_named(
    client: TestClient, people: dict[str, dict[str, str]], catalogue: dict[str, Any]
) -> None:
    sample_id = _sample(client, people, catalogue, "FBS")
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    glucose = _params(sheet)["GLU"]["id"]

    response = _save(client, chem, sample_id, sheet, {"GLU": "five"})

    assert response.status_code == 422
    assert response.json()["field"] == f"value:{glucose}"
    assert "enter a number" in response.json()["message"]


def test_only_received_samples_of_my_section_take_results(
    client: TestClient, people: dict[str, dict[str, str]], catalogue: dict[str, Any]
) -> None:
    waiting = _sample(client, people, catalogue, "FBS", receive=False)
    chem = people["chem"]
    sheet = client.get(f"/v1/results/sample/{waiting}", headers=chem).json()
    assert sheet["can_edit"] is False
    refused = _save(client, chem, waiting, sheet, {"GLU": "5.0"})
    assert refused.json()["code"] == "wrong_step"
    assert "Receive this sample" in refused.json()["message"]

    received = _sample(client, people, catalogue, "FBS")
    other = client.get(f"/v1/results/sample/{received}", headers=people["haem"])
    assert other.json()["code"] == "not_your_section"
    assert client.get(f"/v1/results/sample/{received}", headers=people["desk"]).status_code == 403
