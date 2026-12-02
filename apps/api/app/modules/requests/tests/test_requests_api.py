"""Requests, doctors and payment (PAGES 15-16, FLOWS §3, decision 031), against a real
database. Prices are copied at request time; lab numbers never repeat; only Front Desk
requests and takes payment; only a Manager allows pay later.
"""

import asyncio
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, text

from app.testing import enable_sections, make_lab, make_user, session_headers


def _key(name: str) -> dict[str, str]:
    return {"Idempotency-Key": f"test-key-{name:0>8}"}


def _as(db: Connection, lab: UUID, role: str, email: str) -> dict[str, str]:
    sections = ("chem_path",) if role in ("lab_scientist", "chief_scientist") else ()
    return session_headers(
        db, lab, make_user(db, lab, email, roles=(role,), sections=sections), (role,)
    )


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, "demo")
    enable_sections(db, lab_id, "chem_path")
    return lab_id


@pytest.fixture
def manager(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "manager", "ifeoma@demo-lab.example")


@pytest.fixture
def desk(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "front_desk", "blessing@demo-lab.example")


@pytest.fixture
def tests(client: TestClient, manager: dict[str, str]) -> dict[str, str]:
    """The default catalogue, with FBS and EUCR priced; LFT left unpriced."""
    client.post("/v1/catalogue/defaults", headers=manager)
    ids = {t["code"]: t["id"] for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    client.patch(f"/v1/catalogue/tests/{ids['FBS']}", json={"price_kobo": 150000}, headers=manager)
    client.patch(f"/v1/catalogue/tests/{ids['EUCR']}", json={"price_kobo": 600000}, headers=manager)
    return ids


@pytest.fixture
def patient(client: TestClient, desk: dict[str, str]) -> str:
    body = {"surname": "Eze", "other_names": "Chidinma", "sex": "F", "date_of_birth": "1990-04-12"}
    return str(client.post("/v1/patients", json=body, headers=desk).json()["id"])


def _request(
    client: TestClient, headers: dict[str, str], patient: str, test_ids: list[str], **body: object
) -> Response:
    payload: dict[str, object] = {"patient_id": patient, "test_ids": test_ids} | body
    return client.post("/v1/requests", json=payload, headers=headers)


# ── Making a request ─────────────────────────────────────────────────────
def test_a_request_copies_prices_and_gets_todays_lab_number(
    client: TestClient,
    db: Connection,
    desk: dict[str, str],
    manager: dict[str, str],
    tests: dict[str, str],
    patient: str,
) -> None:
    response = _request(
        client,
        desk,
        patient,
        [tests["FBS"], tests["EUCR"]],
        priority="stat",
        clinical_details="Known diabetic, on metformin.",
    )

    assert response.status_code == 200
    body = response.json()
    today = datetime.now(ZoneInfo("Africa/Lagos")).strftime("%y%m%d")
    assert body["lab_no"] == f"{today}-0001"
    assert body["amount_kobo"] == 750000
    assert body["payment_status"] == "awaiting"
    assert body["priority"] == "stat"
    assert body["doctor"] is None  # self-referred
    assert {i["code"]: i["price_kobo"] for i in body["items"]} == {"FBS": 150000, "EUCR": 600000}

    # A later price change never alters the request (CLAUDE.md "snapshotted").
    client.patch(
        f"/v1/catalogue/tests/{tests['FBS']}", json={"price_kobo": 999900}, headers=manager
    )
    again = client.get(f"/v1/requests/{body['id']}", headers=desk).json()
    assert again["amount_kobo"] == 750000
    assert {i["code"]: i["price_kobo"] for i in again["items"]}["FBS"] == 150000
    entry = db.execute(text("SELECT after FROM audit_log WHERE action = 'request.created'")).one()
    assert entry.after["tests"] == ["FBS", "EUCR"]


def test_lab_numbers_count_up_and_never_repeat(
    client: TestClient, desk: dict[str, str], tests: dict[str, str], patient: str
) -> None:
    numbers = [_request(client, desk, patient, [tests["FBS"]]).json()["lab_no"] for _ in range(3)]
    assert [n[-4:] for n in numbers] == ["0001", "0002", "0003"]


def test_two_desks_at_the_same_moment_get_different_numbers(db: Connection, lab: UUID) -> None:
    from app.core.db import lab_transaction
    from app.modules.requests import repository

    async def one() -> int:
        async with lab_transaction(lab) as session:
            return await repository.next_lab_no(session, lab, datetime(2026, 12, 2).date())

    async def both() -> list[int]:
        return list(await asyncio.gather(*(one() for _ in range(8))))

    numbers = asyncio.run(both(), loop_factory=asyncio.SelectorEventLoop)
    assert sorted(numbers) == list(range(1, 9))


@pytest.mark.parametrize(
    ("which", "code"),
    [("LFT", "test_not_priced"), ("missing", "test_not_found")],
)
def test_only_priced_offered_tests_can_be_requested(
    client: TestClient,
    desk: dict[str, str],
    tests: dict[str, str],
    patient: str,
    which: str,
    code: str,
) -> None:
    test_id = tests.get(which, "01936f3e-0000-7000-8000-00000000dead")
    response = _request(client, desk, patient, [test_id])
    assert response.json()["code"] == code


def test_a_switched_off_test_cannot_be_requested(
    client: TestClient,
    desk: dict[str, str],
    manager: dict[str, str],
    tests: dict[str, str],
    patient: str,
) -> None:
    client.patch(f"/v1/catalogue/tests/{tests['FBS']}", json={"active": False}, headers=manager)
    assert _request(client, desk, patient, [tests["FBS"]]).json()["code"] == "test_not_offered"


def test_a_test_appears_once(
    client: TestClient, desk: dict[str, str], tests: dict[str, str], patient: str
) -> None:
    response = _request(client, desk, patient, [tests["FBS"], tests["FBS"]])
    assert response.json()["code"] == "test_twice"


@pytest.mark.parametrize("role", ["manager", "lab_scientist"])
def test_only_front_desk_makes_requests(
    client: TestClient, db: Connection, lab: UUID, tests: dict[str, str], patient: str, role: str
) -> None:
    headers = _as(db, lab, role, f"{role}@x.example")
    assert _request(client, headers, patient, [tests["FBS"]]).json()["code"] == "not_allowed"


def test_scientists_can_read_a_request_and_its_clinical_details(
    client: TestClient,
    db: Connection,
    lab: UUID,
    desk: dict[str, str],
    tests: dict[str, str],
    patient: str,
) -> None:
    made = _request(client, desk, patient, [tests["FBS"]], clinical_details="Fasting 10 h").json()
    bench = _as(db, lab, "lab_scientist", "tunde@demo-lab.example")
    assert (
        client.get(f"/v1/requests/{made['id']}", headers=bench).json()["clinical_details"]
        == "Fasting 10 h"
    )
    history = client.get(f"/v1/requests/for-patient/{patient}", headers=bench).json()
    assert [r["id"] for r in history] == [made["id"]]


# ── Doctors ──────────────────────────────────────────────────────────────
def test_a_doctor_is_added_once_and_found_by_name(
    client: TestClient, desk: dict[str, str], tests: dict[str, str], patient: str
) -> None:
    body = {"name": "Dr Musa Bello", "phone": "0803 555 0199", "facility": "Ikeja General"}
    doctor = client.post("/v1/doctors", json=body, headers=desk).json()
    same = client.post("/v1/doctors", json=body | {"name": "Musa Bello"}, headers=desk).json()
    assert same["id"] == doctor["id"]  # same phone: same doctor

    found = client.post("/v1/doctors/search", json={"query": "bello"}, headers=desk).json()
    assert [d["id"] for d in found] == [doctor["id"]]

    made = _request(client, desk, patient, [tests["FBS"]], doctor_id=doctor["id"]).json()
    assert made["doctor"] == {
        "id": doctor["id"],
        "name": "Dr Musa Bello",
        "facility": "Ikeja General",
    }


# ── Payment ──────────────────────────────────────────────────────────────
@pytest.fixture
def awaiting(
    client: TestClient, desk: dict[str, str], tests: dict[str, str], patient: str
) -> dict[str, object]:
    return dict(_request(client, desk, patient, [tests["FBS"], tests["EUCR"]]).json())


def test_front_desk_records_the_exact_total_once(
    client: TestClient, db: Connection, desk: dict[str, str], awaiting: dict[str, object]
) -> None:
    url = f"/v1/requests/{awaiting['id']}/payment"
    wrong = client.post(url, json={"method": "pos", "amount_kobo": 700000}, headers=desk)
    assert wrong.json()["code"] == "amount_mismatch"

    paid = client.post(
        url, json={"method": "pos", "amount_kobo": 750000}, headers=desk | _key("pay")
    )
    replay = client.post(
        url, json={"method": "pos", "amount_kobo": 750000}, headers=desk | _key("pay")
    )
    assert paid.json()["payment_status"] == "paid"
    assert paid.json()["payment_method"] == "pos"
    assert replay.json()["payment_status"] == "paid"  # a retry: the same answer, no second payment
    again = client.post(url, json={"method": "cash", "amount_kobo": 750000}, headers=desk)
    assert again.json()["code"] == "already_paid"
    count = db.execute(
        text("SELECT count(*) FROM audit_log WHERE action = 'request.paid'")
    ).scalar()
    assert count == 1


def test_only_a_manager_allows_pay_later_and_it_can_be_settled(
    client: TestClient, desk: dict[str, str], manager: dict[str, str], awaiting: dict[str, object]
) -> None:
    url = f"/v1/requests/{awaiting['id']}/pay-later"
    assert client.post(url, json={"reason": "AXA Mansard HMO"}, headers=desk).status_code == 403

    later = client.post(url, json={"reason": "AXA Mansard HMO"}, headers=manager).json()
    assert (later["payment_status"], later["pay_later_reason"]) == ("pay_later", "AXA Mansard HMO")

    settled = client.post(
        f"/v1/requests/{awaiting['id']}/payment",
        json={"method": "transfer", "amount_kobo": 750000},
        headers=desk,
    ).json()
    assert (settled["payment_status"], settled["pay_later_reason"]) == ("paid", None)


def test_the_database_insists_paid_has_method_time_and_person(
    db: Connection, awaiting: dict[str, object]
) -> None:
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError, match="paid_has_details"):
        db.execute(
            text("UPDATE requests SET payment_status = 'paid' WHERE id = :id"),
            {"id": awaiting["id"]},
        )


def test_another_labs_requests_are_invisible(
    client: TestClient, db: Connection, awaiting: dict[str, object]
) -> None:
    other = make_lab(db, "other")
    them = _as(db, other, "front_desk", "x@other.example")
    assert client.get(f"/v1/requests/{awaiting['id']}", headers=them).status_code == 404


# ── Containers and labels (FLOWS §3.4, decision 033) ─────────────────────
@pytest.fixture
def priced(client: TestClient, manager: dict[str, str], tests: dict[str, str]) -> dict[str, str]:
    client.patch(
        f"/v1/catalogue/tests/{tests['RBS']}", json={"price_kobo": 120000}, headers=manager
    )
    return tests


def test_tests_sharing_a_specimen_share_a_container(
    client: TestClient, db: Connection, desk: dict[str, str], priced: dict[str, str], patient: str
) -> None:
    made = _request(client, desk, patient, [priced["FBS"], priced["RBS"], priced["EUCR"]]).json()

    lab_no = made["lab_no"]
    containers = {c["barcode"]: c for c in made["containers"]}
    assert containers[f"{lab_no}-CP1"]["tests"] == ["FBS", "RBS"]  # one fluoride tube
    assert containers[f"{lab_no}-CP1"]["container"].startswith("Fluoride")
    assert containers[f"{lab_no}-CP2"]["tests"] == ["EUCR"]  # one plain tube
    assert all(c["status"] == "awaiting_collection" for c in containers.values())
    events = db.execute(text("SELECT count(*) FROM sample_events")).scalar()
    assert events == 2  # each container's timeline starts


def test_each_section_gets_its_own_container(
    client: TestClient,
    db: Connection,
    lab: UUID,
    desk: dict[str, str],
    manager: dict[str, str],
    priced: dict[str, str],
    patient: str,
) -> None:
    enable_sections(db, lab, "haematology")
    serum = next(
        s["id"]
        for s in client.get("/v1/catalogue/specimens", headers=manager).json()
        if s["code"] == "SERUM"
    )
    haem = client.post(
        "/v1/catalogue/tests",
        json={
            "section": "haematology",
            "code": "ESR2",
            "name": "Serum test in haematology",
            "specimen_type_id": serum,
            "tat_minutes": 60,
            "price_kobo": 50000,
            "parameters": [{"code": "X", "name": "X"}],
        },
        headers=manager,
    ).json()

    made = _request(client, desk, patient, [priced["EUCR"], haem["id"]]).json()

    assert sorted(c["barcode"][-3:] for c in made["containers"]) == ["CP1", "HM1"]


def test_labels_wait_for_payment_then_show_patient_and_barcodes(
    client: TestClient, db: Connection, desk: dict[str, str], priced: dict[str, str], patient: str
) -> None:
    made = _request(client, desk, patient, [priced["FBS"], priced["EUCR"]]).json()
    url = f"/v1/requests/{made['id']}/labels"
    assert client.get(url, headers=desk).json()["code"] == "not_paid"

    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    labels = client.get(url, headers=desk).json()

    assert labels["patient_name"] == "EZE, Chidinma"
    assert labels["lab_no"] == made["lab_no"]
    assert [label["barcode"] for label in labels["labels"]] == [
        f"{made['lab_no']}-CP1",
        f"{made['lab_no']}-CP2",
    ]
    assert all(
        label["barcode_image"].startswith("data:image/svg+xml;base64,")
        for label in labels["labels"]
    )

    printed = client.post(f"{url}/printed", headers=desk)
    assert printed.status_code == 200
    entry = db.execute(
        text("SELECT after FROM audit_log WHERE action = 'request.labels_printed'")
    ).one()
    assert len(entry.after["labels"]) == 2


def test_pay_later_lets_labels_print(
    client: TestClient,
    desk: dict[str, str],
    manager: dict[str, str],
    priced: dict[str, str],
    patient: str,
) -> None:
    made = _request(client, desk, patient, [priced["FBS"]]).json()
    client.post(f"/v1/requests/{made['id']}/pay-later", json={"reason": "HMO"}, headers=manager)
    assert len(client.get(f"/v1/requests/{made['id']}/labels", headers=desk).json()["labels"]) == 1


def test_a_request_from_before_samples_gets_its_containers(
    client: TestClient, db: Connection, desk: dict[str, str], priced: dict[str, str], patient: str
) -> None:
    made = _request(client, desk, patient, [priced["FBS"]]).json()
    # As if made before this slice: no containers yet.
    db.execute(text("DELETE FROM sample_events"))
    db.execute(text("DELETE FROM sample_tests"))
    db.execute(text("DELETE FROM samples"))

    again = client.get(f"/v1/requests/{made['id']}", headers=desk).json()

    assert [c["barcode"] for c in again["containers"]] == [f"{made['lab_no']}-CP1"]


def test_only_front_desk_records_printing(
    client: TestClient,
    manager: dict[str, str],
    desk: dict[str, str],
    priced: dict[str, str],
    patient: str,
) -> None:
    made = _request(client, desk, patient, [priced["FBS"]]).json()
    client.post(f"/v1/requests/{made['id']}/pay-later", json={"reason": "HMO"}, headers=manager)
    response = client.post(f"/v1/requests/{made['id']}/labels/printed", headers=manager)
    assert response.status_code == 403
