"""Haematology results (SCOPE, PAGES 22, decision 047): the FBC with its differential
and absolute counts, the blood film, blood group and genotype as choices, ranges by sex,
and a differential that must add up to 100%."""

from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.results import clinical
from app.testing import enable_sections, make_lab, make_user, session_headers


# ── Calculations (no database) ───────────────────────────────────────────
def test_absolute_counts_come_from_the_wbc_and_the_percentage() -> None:
    worked = clinical.calculate(
        "abs_neutrophils", {"WBC": Decimal("8.2"), "NEUTP": Decimal("62.0")}, "F", 30
    )
    assert worked.value == Decimal("5.084")  # 8.2 times 62 / 100, rounded later to 2 dp
    missing = clinical.calculate("abs_basophils", {"WBC": Decimal("8.2")}, "F", 30)
    assert missing.value is None and "basophil" in (missing.note or "")


@pytest.mark.parametrize(
    ("values", "problem"),
    [
        ({"NEUTP": "62", "LYMPHP": "30", "MONOP": "5", "EOSP": "2.5", "BASOP": "0.5"}, False),
        ({"NEUTP": "62", "LYMPHP": "30", "MONOP": "5", "EOSP": "2.5", "BASOP": "1.2"}, False),
        ({"NEUTP": "62", "LYMPHP": "30", "MONOP": "5", "EOSP": "2.5", "BASOP": "3"}, True),
        ({"NEUTP": "62", "LYMPHP": "30"}, False),  # not complete yet: not judged
    ],
)
def test_the_differential_must_total_100(values: dict[str, str], problem: bool) -> None:
    found = clinical.differential_problem({k: Decimal(v) for k, v in values.items()})
    assert (found is not None) is problem
    if problem:
        assert found == "The differential adds up to 102.5%. It must total 100%."


# ── Through the API ──────────────────────────────────────────────────────
def _as(db: Connection, lab: UUID, role: str, email: str, *sections: str) -> dict[str, str]:
    user = make_user(db, lab, email, roles=(role,), sections=sections)
    return session_headers(db, lab, user, (role,), sections)


@pytest.fixture
def people(db: Connection) -> dict[str, dict[str, str]]:
    lab = make_lab(db, "demo")
    enable_sections(db, lab, "chem_path", "haematology")
    return {
        "manager": _as(db, lab, "manager", "ifeoma@demo-lab.example"),
        "desk": _as(db, lab, "front_desk", "blessing@demo-lab.example"),
        "haem": _as(db, lab, "lab_scientist", "musa@demo-lab.example", "haematology"),
        "chem": _as(db, lab, "lab_scientist", "tunde@demo-lab.example", "chem_path"),
    }


def _received(client: TestClient, people: dict[str, dict[str, str]], *codes: str) -> str:
    manager, desk = people["manager"], people["desk"]
    client.post("/v1/catalogue/defaults", headers=manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    for code in codes:
        client.patch(
            f"/v1/catalogue/tests/{tests[code]['id']}", json={"price_kobo": 2000}, headers=manager
        )
    patient = client.post(
        "/v1/patients",
        json={
            "surname": "Bello",
            "other_names": "Amina",
            "sex": "F",
            "date_of_birth": "1990-05-01",
        },
        headers=desk,
    ).json()["id"]
    made = client.post(
        "/v1/requests",
        json={"patient_id": patient, "test_ids": [tests[c]["id"] for c in codes]},
        headers=desk,
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    [tube] = made["containers"]  # every haematology test shares one EDTA tube
    assert tube["specimen_name"] == "EDTA whole blood"
    client.post(f"/v1/samples/{tube['id']}/collect", json={}, headers=desk)
    received = client.post(f"/v1/samples/{tube['id']}/receive", headers=people["haem"])
    assert received.status_code == 200, received.text
    return str(tube["id"])


def _save(
    client: TestClient, headers: dict[str, str], sample: str, values: dict[str, dict[str, str]]
) -> Any:
    sheet = client.get(f"/v1/results/sample/{sample}", headers=headers).json()
    body = []
    for test in sheet["tests"]:
        ids = {p["code"]: p["id"] for p in test["parameters"]}
        typed = values.get(test["code"], {})
        if typed:
            body.append(
                {
                    "test_id": test["id"],
                    "values": [{"parameter_id": ids[c], "value": v} for c, v in typed.items()],
                }
            )
    return client.put(f"/v1/results/sample/{sample}", json={"tests": body}, headers=headers)


FBC = {
    "WBC": "8.2",
    "RBC": "4.10",
    "HB": "6.5",  # critical low
    "HCT": "21.0",
    "MCV": "51",
    "MCH": "15.9",
    "MCHC": "31.0",
    "RDW": "18.2",
    "PLT": "312",
    "NEUTP": "62.0",
    "LYMPHP": "30.0",
    "MONOP": "5.0",
    "EOSP": "2.5",
    "BASOP": "0.5",
}


def test_an_fbc_is_entered_flagged_and_calculated(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    sample = _received(client, people, "FBC", "FILM", "GROUP", "GENO", "ESR")
    saved = _save(
        client,
        people["haem"],
        sample,
        {
            "FBC": FBC,
            "FILM": {
                "RBCMORPH": "Microcytic hypochromic",
                "WBCMORPH": "Normal in number and morphology",
                "PLTMORPH": "Adequate",
                "MP": "Not seen",
                "FILMNOTE": "Pencil cells seen. Suggest iron studies.",
            },
            "GROUP": {"ABO": "O", "RHD": "Positive"},
            "GENO": {"GENO": "AS"},
            "ESR": {"ESR": "35"},
        },
    )

    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["status"] == "resulted"
    fbc = next(t for t in body["tests"] if t["code"] == "FBC")
    p = {x["code"]: x for x in fbc["parameters"]}
    assert (p["HB"]["current"]["value"], p["HB"]["current"]["flag"]) == ("6.5", "CL")
    assert (p["MCV"]["current"]["flag"], p["RDW"]["current"]["flag"]) == ("L", "H")
    assert p["NEUT"]["current"]["value"] == "5.08"  # 8.2 times 62% = 5.084, shown to 2 dp
    assert p["BASO"]["current"]["value"] == "0.04"
    esr = next(t for t in body["tests"] if t["code"] == "ESR")["parameters"][0]
    assert esr["current"]["flag"] == "H"  # female upper limit 20
    geno = next(t for t in body["tests"] if t["code"] == "GENO")["parameters"][0]
    assert (geno["current"]["value"], geno["current"]["flag"]) == ("AS", None)
    # The critical Hb opened an alert for the section's Chief Scientists (decision 045).
    alert = db.execute(text("SELECT parameter_code, section, level FROM critical_alerts")).one()
    assert (alert.parameter_code, alert.section, alert.level) == ("HB", "haematology", 2)


def test_a_differential_that_does_not_total_100_is_refused(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    sample = _received(client, people, "FBC")
    wrong = {**FBC, "BASOP": "3.0"}

    refused = _save(client, people["haem"], sample, {"FBC": wrong})

    assert refused.status_code == 422
    assert refused.json()["code"] == "differential_total"
    assert "102.5%" in refused.json()["message"]


def test_choices_must_be_from_the_list_and_sections_stay_apart(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    sample = _received(client, people, "GENO")
    bad = _save(client, people["haem"], sample, {"GENO": {"GENO": "AX"}})
    assert bad.status_code == 422
    # A chemical pathology scientist can't open a haematology sample.
    assert client.get(f"/v1/results/sample/{sample}", headers=people["chem"]).status_code == 403
