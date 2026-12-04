"""The section worklist (PAGES 20, FLOWS §4.2, decision 036): received samples of one
section, STAT first, then the earliest due; only that section's scientists see it.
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
        "haem": _as(db, lab, "lab_scientist", "musa@demo-lab.example", "haematology"),
    }


@pytest.fixture
def fbs(client: TestClient, people: dict[str, dict[str, str]]) -> dict[str, Any]:
    manager = people["manager"]
    client.post("/v1/catalogue/defaults", headers=manager)
    ids = {t["code"]: t["id"] for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    client.patch(f"/v1/catalogue/tests/{ids['FBS']}", json={"price_kobo": 150000}, headers=manager)
    return ids


def _received(
    client: TestClient,
    people: dict[str, dict[str, str]],
    fbs: dict[str, Any],
    surname: str,
    *,
    stat: bool = False,
) -> str:
    """A paid, collected and received FBS sample; its id."""
    desk = people["desk"]
    body = {"surname": surname, "other_names": "Ada", "sex": "F", "date_of_birth": "1990-04-12"}
    patient = client.post("/v1/patients", json=body, headers=desk).json()["id"]
    made = client.post(
        "/v1/requests",
        json={
            "patient_id": patient,
            "test_ids": [fbs["FBS"]],
            "priority": "stat" if stat else "routine",
        },
        headers=desk,
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = str(made["containers"][0]["id"])
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)
    client.post(f"/v1/samples/{sample_id}/receive", headers=people["chem"])
    return sample_id


def test_stat_first_then_earliest_due(
    client: TestClient,
    db: Connection,
    people: dict[str, dict[str, str]],
    fbs: dict[str, Any],
) -> None:
    late = _received(client, people, fbs, "Late")
    soon = _received(client, people, fbs, "Soon")
    urgent = _received(client, people, fbs, "Urgent", stat=True)
    for sample_id, minutes in ((late, 120), (soon, 30), (urgent, 240)):
        db.execute(
            text("UPDATE samples SET due_at = now() + make_interval(mins => :m) WHERE id = :id"),
            {"m": minutes, "id": sample_id},
        )

    worklist = client.get(
        "/v1/samples/worklist", params={"section": "chem_path"}, headers=people["chem"]
    ).json()

    assert [item["patient_name"] for item in worklist["items"]] == [
        "URGENT, Ada",  # STAT beats an earlier due time
        "SOON, Ada",
        "LATE, Ada",
    ]
    assert worklist["items"][0]["is_stat"] is True
    assert worklist["items"][0]["tests"] == ["FBS"]
    assert worklist["truncated"] is False


def test_only_received_samples_are_on_the_bench(
    client: TestClient, people: dict[str, dict[str, str]], fbs: dict[str, Any]
) -> None:
    sample_id = _received(client, people, fbs, "Eze")
    chem = people["chem"]
    url, params = "/v1/samples/worklist", {"section": "chem_path"}
    assert len(client.get(url, params=params, headers=chem).json()["items"]) == 1

    client.post(f"/v1/samples/{sample_id}/reject", json={"reason": "clotted"}, headers=chem)

    assert client.get(url, params=params, headers=chem).json()["items"] == []


def test_only_the_sections_scientists_see_its_worklist(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    url, params = "/v1/samples/worklist", {"section": "chem_path"}
    assert client.get(url, params=params, headers=people["haem"]).json()["code"] == (
        "not_your_section"
    )
    assert client.get(url, params=params, headers=people["desk"]).status_code == 403
    assert client.get(url, params=params, headers=people["manager"]).status_code == 403
    assert client.get(url, params={"section": "nope"}, headers=people["chem"]).status_code == 422


def test_requests_copy_stat_onto_their_containers(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], fbs: dict[str, Any]
) -> None:
    _received(client, people, fbs, "Urgent", stat=True)
    assert db.execute(text("SELECT is_stat FROM samples")).scalar_one() is True
