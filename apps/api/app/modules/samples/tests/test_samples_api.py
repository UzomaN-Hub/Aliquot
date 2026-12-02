"""A sample's life (FLOWS §3.5 and §4.1, decision 035), against a real database:
collected by Front Desk, then received or rejected by its own section's scientists;
a rejection brings a recollection on the same request.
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
def manager(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "manager", "ifeoma@demo-lab.example")


@pytest.fixture
def desk(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "front_desk", "blessing@demo-lab.example")


@pytest.fixture
def chem(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "lab_scientist", "tunde@demo-lab.example", "chem_path")


@pytest.fixture
def haem(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "chief_scientist", "amaka@demo-lab.example", "haematology")


@pytest.fixture
def paid(client: TestClient, manager: dict[str, str], desk: dict[str, str]) -> dict[str, Any]:
    """A paid request for FBS (fluoride tube, CP1), not yet collected."""
    client.post("/v1/catalogue/defaults", headers=manager)
    ids = {t["code"]: t["id"] for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    client.patch(f"/v1/catalogue/tests/{ids['FBS']}", json={"price_kobo": 150000}, headers=manager)
    body = {"surname": "Eze", "other_names": "Chidinma", "sex": "F", "date_of_birth": "1990-04-12"}
    patient = client.post("/v1/patients", json=body, headers=desk).json()["id"]
    made = client.post(
        "/v1/requests", json={"patient_id": patient, "test_ids": [ids["FBS"]]}, headers=desk
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    return {**made, "sample": made["containers"][0]}


def _collect(client: TestClient, desk: dict[str, str], sample_id: str) -> Any:
    return client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)


def _events(db: Connection) -> list[tuple[str | None, str]]:
    rows = db.execute(text("SELECT from_status, to_status FROM sample_events ORDER BY at, id"))
    return [(r.from_status, r.to_status) for r in rows]


# ── Collect ───────────────────────────────────────────────────────────────
def test_front_desk_marks_a_paid_sample_collected(
    client: TestClient, db: Connection, desk: dict[str, str], paid: dict[str, Any]
) -> None:
    response = _collect(client, desk, paid["sample"]["id"])

    assert response.status_code == 200, response.text
    sample = response.json()
    assert sample["status"] == "collected"
    assert sample["collected_at"] is not None
    assert sample["patient"]["name"] == "EZE, Chidinma"
    assert _events(db)[-1] == ("awaiting_collection", "collected")
    audit = db.execute(text("SELECT after FROM audit_log WHERE action = 'sample.collected'")).one()
    assert audit.after["barcode"] == paid["sample"]["barcode"]
    # Twice is refused: it's already collected.
    assert _collect(client, desk, paid["sample"]["id"]).json()["code"] == "wrong_step"


def test_unpaid_samples_cant_be_collected(
    client: TestClient, manager: dict[str, str], desk: dict[str, str], paid: dict[str, Any]
) -> None:
    unpaid = client.post(
        "/v1/requests",
        json={"patient_id": paid["patient_id"], "test_ids": [paid["items"][0]["test_id"]]},
        headers=desk,
    ).json()
    response = _collect(client, desk, unpaid["containers"][0]["id"])
    assert response.json()["code"] == "not_paid"


def test_only_front_desk_collects(
    client: TestClient, chem: dict[str, str], paid: dict[str, Any]
) -> None:
    assert _collect(client, chem, paid["sample"]["id"]).status_code == 403


# ── Find by barcode ───────────────────────────────────────────────────────
def test_reception_finds_a_sample_by_its_scanned_barcode(
    client: TestClient, chem: dict[str, str], paid: dict[str, Any]
) -> None:
    barcode = paid["sample"]["barcode"]
    found = client.get(f"/v1/samples/barcode/ {barcode.lower()} ", headers=chem).json()
    assert (found["barcode"], found["request"]["lab_no"]) == (barcode, paid["lab_no"])
    assert found["tests"] == ["FBS"]
    missing = client.get("/v1/samples/barcode/261202-9999-CP1", headers=chem)
    assert missing.json()["code"] == "sample_not_found"
    junk = client.get("/v1/samples/barcode/not-a-barcode", headers=chem)
    assert junk.status_code == 404


# ── Receive ───────────────────────────────────────────────────────────────
def test_receive_starts_the_turnaround_clock(
    client: TestClient,
    db: Connection,
    desk: dict[str, str],
    chem: dict[str, str],
    paid: dict[str, Any],
) -> None:
    sample_id = paid["sample"]["id"]
    early = client.post(f"/v1/samples/{sample_id}/receive", headers=chem)
    assert early.json()["code"] == "wrong_step"  # not collected yet
    assert "hasn't marked this sample collected" in early.json()["message"]

    _collect(client, desk, sample_id)
    received = client.post(f"/v1/samples/{sample_id}/receive", headers=chem).json()

    assert received["status"] == "received"
    gap = db.execute(
        text("SELECT extract(epoch FROM due_at - received_at) FROM samples WHERE id = :id"),
        {"id": sample_id},
    ).scalar()
    tat = db.execute(text("SELECT tat_minutes FROM tests WHERE code = 'FBS'")).scalar_one()
    assert gap == tat * 60


def test_only_the_samples_own_section_receives_it(
    client: TestClient,
    desk: dict[str, str],
    haem: dict[str, str],
    manager: dict[str, str],
    paid: dict[str, Any],
) -> None:
    sample_id = paid["sample"]["id"]
    _collect(client, desk, sample_id)

    other_section = client.post(f"/v1/samples/{sample_id}/receive", headers=haem).json()
    assert other_section["code"] == "not_your_section"
    assert "Chemical Pathology" in other_section["message"]
    assert client.post(f"/v1/samples/{sample_id}/receive", headers=manager).status_code == 403
    assert client.post(f"/v1/samples/{sample_id}/receive", headers=desk).status_code == 403


# ── Reject ────────────────────────────────────────────────────────────────
def test_reject_with_a_reason_makes_a_recollection_on_the_same_request(
    client: TestClient,
    db: Connection,
    desk: dict[str, str],
    chem: dict[str, str],
    paid: dict[str, Any],
) -> None:
    sample = paid["sample"]
    _collect(client, desk, sample["id"])

    rejected = client.post(
        f"/v1/samples/{sample['id']}/reject", json={"reason": "haemolysed"}, headers=chem
    ).json()

    assert (rejected["status"], rejected["rejection_reason"]) == ("rejected", "haemolysed")
    lab_no = paid["lab_no"]
    assert rejected["recollection"] == f"{lab_no}-CP2"
    again = client.get(f"/v1/samples/barcode/{lab_no}-CP2", headers=chem).json()
    assert again["status"] == "awaiting_collection"
    assert (again["tests"], again["recollection_of"]) == (["FBS"], sample["barcode"])
    assert again["container"] == sample["container"]

    # The request shows both; the labels print only the new one.
    request = client.get(f"/v1/requests/{paid['id']}", headers=desk).json()
    assert [c["status"] for c in request["containers"]] == ["rejected", "awaiting_collection"]
    labels = client.get(f"/v1/requests/{paid['id']}/labels", headers=desk).json()
    assert [label["barcode"] for label in labels["labels"]] == [f"{lab_no}-CP2"]

    after = db.execute(text("SELECT after FROM audit_log WHERE action = 'sample.rejected'")).one()
    assert after.after["recollection"] == f"{lab_no}-CP2"


def test_a_received_sample_can_still_be_rejected_but_not_received_again(
    client: TestClient, desk: dict[str, str], chem: dict[str, str], paid: dict[str, Any]
) -> None:
    sample_id = paid["sample"]["id"]
    _collect(client, desk, sample_id)
    client.post(f"/v1/samples/{sample_id}/receive", headers=chem)
    again = client.post(f"/v1/samples/{sample_id}/receive", headers=chem)
    assert again.json()["code"] == "wrong_step"

    rejected = client.post(
        f"/v1/samples/{sample_id}/reject", json={"reason": "clotted"}, headers=chem
    )
    assert rejected.json()["status"] == "rejected"
    twice = client.post(f"/v1/samples/{sample_id}/reject", json={"reason": "clotted"}, headers=chem)
    assert "Its recollection has a new barcode" in twice.json()["message"]


def test_other_needs_a_note(
    client: TestClient, desk: dict[str, str], chem: dict[str, str], paid: dict[str, Any]
) -> None:
    sample_id = paid["sample"]["id"]
    _collect(client, desk, sample_id)
    bare = client.post(f"/v1/samples/{sample_id}/reject", json={"reason": "other"}, headers=chem)
    assert (bare.status_code, bare.json()["field"]) == (422, "note")
    noted = client.post(
        f"/v1/samples/{sample_id}/reject",
        json={"reason": "other", "note": "Leaked in transit"},
        headers=chem,
    )
    assert noted.status_code == 200


def test_a_retried_receive_with_the_same_key_happens_once(
    client: TestClient,
    db: Connection,
    desk: dict[str, str],
    chem: dict[str, str],
    paid: dict[str, Any],
) -> None:
    sample_id = paid["sample"]["id"]
    _collect(client, desk, sample_id)
    key = {"Idempotency-Key": "receive-key-00000001"}
    first = client.post(f"/v1/samples/{sample_id}/receive", headers=chem | key)
    second = client.post(f"/v1/samples/{sample_id}/receive", headers=chem | key)
    assert first.json() == second.json()
    received = db.execute(
        text("SELECT count(*) FROM sample_events WHERE to_status = 'received'")
    ).scalar()
    assert received == 1
