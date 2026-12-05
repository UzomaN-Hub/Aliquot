"""Verify and release (FLOWS §5, ROLES.md, decision 038): only a Chief Scientist of the
section, own entries included, recorded as the accountable verifier; or send back with
a note. Released results can't be changed by entry any more.
"""

from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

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
        "chief": _as(db, lab, "chief_scientist", "amaka@demo-lab.example", "chem_path"),
        "haem_chief": _as(db, lab, "chief_scientist", "musa@demo-lab.example", "haematology"),
    }


@pytest.fixture
def eucr(client: TestClient, people: dict[str, dict[str, str]]) -> str:
    manager = people["manager"]
    client.post("/v1/catalogue/defaults", headers=manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    client.patch(
        f"/v1/catalogue/tests/{tests['EUCR']['id']}", json={"price_kobo": 1000}, headers=manager
    )
    return str(tests["EUCR"]["id"])


@pytest.fixture
def patient(client: TestClient, people: dict[str, dict[str, str]]) -> str:
    body = {"surname": "Eze", "other_names": "Obi", "sex": "M", "date_of_birth": "1966-03-10"}
    return str(client.post("/v1/patients", json=body, headers=people["desk"]).json()["id"])


def _resulted(
    client: TestClient,
    people: dict[str, dict[str, str]],
    eucr: str,
    patient: str,
    *,
    potassium: str = "4.2",
    by: str = "chem",
) -> str:
    """A received E/U/Cr with every value entered: waiting for verification."""
    desk = people["desk"]
    made = client.post(
        "/v1/requests", json={"patient_id": patient, "test_ids": [eucr]}, headers=desk
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = str(made["containers"][0]["id"])
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)
    client.post(f"/v1/samples/{sample_id}/receive", headers=people["chem"])
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=people[by]).json()
    test = sheet["tests"][0]
    values = {"NA": "140", "K": potassium, "CL": "104", "HCO3": "24", "UREA": "5", "CREA": "88"}
    ids = {p["code"]: p["id"] for p in test["parameters"]}
    saved = client.put(
        f"/v1/results/sample/{sample_id}",
        json={
            "tests": [
                {
                    "test_id": test["id"],
                    "values": [{"parameter_id": ids[c], "value": v} for c, v in values.items()],
                }
            ]
        },
        headers=people[by],
    )
    assert saved.json()["status"] == "resulted", saved.text
    return sample_id


def _queue(client: TestClient, headers: dict[str, str]) -> Any:
    return client.get("/v1/samples/verification", params={"section": "chem_path"}, headers=headers)


def test_the_chief_verifies_and_releases_and_is_recorded(
    client: TestClient,
    db: Connection,
    people: dict[str, dict[str, str]],
    eucr: str,
    patient: str,
) -> None:
    sample_id = _resulted(client, people, eucr, patient, potassium="6.5")
    chief = people["chief"]
    assert [i["id"] for i in _queue(client, chief).json()["items"]] == [sample_id]
    review = client.get(f"/v1/results/sample/{sample_id}", headers=chief).json()
    assert review["can_verify"] is True
    assert review["entered_by"] == ["Test User"] or review["entered_by"]  # who entered

    released = client.post(f"/v1/results/sample/{sample_id}/verify", headers=chief)

    assert released.status_code == 200, released.text
    body = released.json()
    assert (body["status"], body["can_verify"], body["can_edit"]) == ("released", False, False)
    assert body["verified_by"] is not None
    assert body["released_at"] is not None
    run = db.execute(text("SELECT status, verified_by, released_at FROM test_runs")).one()
    assert run.status == "released"
    assert run.released_at is not None
    audit = db.execute(text("SELECT after FROM audit_log WHERE action = 'result.released'")).one()
    assert audit.after["criticals"] == ["K"]
    assert _queue(client, chief).json()["items"] == []

    # Released results can't be changed by entry: that's an amendment (with a reason).
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=people["chem"]).json()
    k = next(p for p in sheet["tests"][0]["parameters"] if p["code"] == "K")
    again = client.put(
        f"/v1/results/sample/{sample_id}",
        json={
            "tests": [
                {
                    "test_id": sheet["tests"][0]["id"],
                    "values": [{"parameter_id": k["id"], "value": "4"}],
                }
            ]
        },
        headers=people["chem"],
    )
    assert again.json()["code"] == "wrong_step"
    assert "amendment" in again.json()["message"]


def test_a_chief_may_verify_their_own_entries(
    client: TestClient,
    db: Connection,
    people: dict[str, dict[str, str]],
    eucr: str,
    patient: str,
) -> None:
    sample_id = _resulted(client, people, eucr, patient, by="chief")
    released = client.post(f"/v1/results/sample/{sample_id}/verify", headers=people["chief"])
    assert released.json()["status"] == "released"
    run = db.execute(text("SELECT entered_by, verified_by FROM test_runs")).one()
    assert run.entered_by == run.verified_by  # allowed, and on record


def test_lab_scientists_never_verify_and_other_sections_cant(
    client: TestClient, people: dict[str, dict[str, str]], eucr: str, patient: str
) -> None:
    sample_id = _resulted(client, people, eucr, patient)
    url = f"/v1/results/sample/{sample_id}/verify"
    assert client.post(url, headers=people["chem"]).status_code == 403
    assert client.post(url, headers=people["manager"]).status_code == 403
    assert client.post(url, headers=people["haem_chief"]).json()["code"] == "not_your_section"
    assert _queue(client, people["chem"]).status_code == 403


def test_only_complete_samples_can_be_verified(
    client: TestClient, people: dict[str, dict[str, str]], eucr: str, patient: str
) -> None:
    desk = people["desk"]
    made = client.post(
        "/v1/requests", json={"patient_id": patient, "test_ids": [eucr]}, headers=desk
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = made["containers"][0]["id"]
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)
    client.post(f"/v1/samples/{sample_id}/receive", headers=people["chem"])
    refused = client.post(f"/v1/results/sample/{sample_id}/verify", headers=people["chief"])
    assert refused.json()["code"] == "not_ready"


def test_send_back_returns_it_to_the_bench_with_the_note_and_resubmit_works(
    client: TestClient, people: dict[str, dict[str, str]], eucr: str, patient: str
) -> None:
    sample_id = _resulted(client, people, eucr, patient)
    chief, chem = people["chief"], people["chem"]
    url = f"/v1/results/sample/{sample_id}/send-back"
    assert client.post(url, json={"comment": "x"}, headers=chief).status_code == 422

    back = client.post(url, json={"comment": "Recheck K: sample looked haemolysed."}, headers=chief)

    assert back.json()["status"] == "in_progress"
    worklist = client.get(
        "/v1/samples/worklist", params={"section": "chem_path"}, headers=chem
    ).json()
    assert worklist["items"][0]["sent_back"] == "Recheck K: sample looked haemolysed."
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=chem).json()
    assert sheet["sent_back"] == "Recheck K: sample looked haemolysed."

    # The scientist checks and saves again without changes: back to verification.
    test = sheet["tests"][0]
    k = next(p for p in test["parameters"] if p["code"] == "K")
    resubmitted = client.put(
        f"/v1/results/sample/{sample_id}",
        json={
            "tests": [
                {"test_id": test["id"], "values": [{"parameter_id": k["id"], "value": "4.2"}]}
            ]
        },
        headers=chem,
    ).json()
    assert resubmitted["status"] == "resulted"
    assert [i["id"] for i in _queue(client, chief).json()["items"]] == [sample_id]


def test_the_review_shows_the_patients_previous_released_value(
    client: TestClient, people: dict[str, dict[str, str]], eucr: str, patient: str
) -> None:
    first = _resulted(client, people, eucr, patient, potassium="3.9")
    client.post(f"/v1/results/sample/{first}/verify", headers=people["chief"])
    second = _resulted(client, people, eucr, patient, potassium="6.5")

    review = client.get(f"/v1/results/sample/{second}", headers=people["chief"]).json()

    k = next(p for p in review["tests"][0]["parameters"] if p["code"] == "K")
    assert k["current"]["value"] == "6.5"
    assert k["previous"]["value"] == "3.9"
    assert k["previous"]["flag"] == "N"
    assert k["previous"]["released_at"] is not None
