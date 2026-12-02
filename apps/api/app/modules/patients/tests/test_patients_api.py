"""Patients (PAGES 12-14, FLOWS §3, decision 029), against a real database.

Front Desk registers; everyone signed in searches. Search forgives typos and partial
names, finds phones however they're typed, and never crosses labs. Possible
duplicates are shown before a new patient is made.
"""

from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, text

from app.modules.patients.service import birth_date
from app.testing import make_lab, make_user, session_headers

LAGOS = ZoneInfo("Africa/Lagos")


@pytest.fixture
def lab(db: Connection) -> UUID:
    return make_lab(db, "demo")


def _as(db: Connection, lab: UUID, role: str, email: str) -> dict[str, str]:
    sections = ("chem_path",) if role in ("lab_scientist", "chief_scientist") else ()
    user = make_user(db, lab, email, roles=(role,), sections=sections)
    return session_headers(db, lab, user, (role,))


@pytest.fixture
def desk(db: Connection, lab: UUID) -> dict[str, str]:
    return _as(db, lab, "front_desk", "blessing@demo-lab.example")


def _register(client: TestClient, headers: dict[str, str], **body: object) -> Response:
    payload: dict[str, object] = {
        "surname": "Eze",
        "other_names": "Chidinma Grace",
        "sex": "F",
        "date_of_birth": "1990-04-12",
        "phone": "0803 123 4567",
    } | body
    return client.post("/v1/patients", json=payload, headers=headers)


def _search(client: TestClient, headers: dict[str, str], query: str) -> list[str]:
    response = client.post("/v1/patients/search", json={"query": query}, headers=headers)
    assert response.status_code == 200, response.json()
    return [f"{p['surname']} {p['other_names']}" for p in response.json()]


# ── Registering ──────────────────────────────────────────────────────────
def test_front_desk_registers_a_patient(
    client: TestClient, db: Connection, desk: dict[str, str]
) -> None:
    response = _register(client, desk, surname="  Eze ", other_names="Chidinma   Grace")

    assert response.status_code == 200
    body = response.json()
    assert (body["surname"], body["other_names"]) == ("Eze", "Chidinma Grace")  # tidied
    assert body["phone"] == "2348031234567"  # one stored form
    assert body["dob_estimated"] is False
    actions = list(db.execute(text("SELECT action FROM audit_log")).scalars())
    assert actions == ["patient.registered"]


def test_an_age_becomes_an_estimated_birth_date(client: TestClient, desk: dict[str, str]) -> None:
    body = _register(client, desk, date_of_birth=None, age_value=30, phone=None).json()
    today = datetime.now(LAGOS).date()
    assert body["date_of_birth"] == today.replace(year=today.year - 30).isoformat()
    assert body["dob_estimated"] is True


def test_birth_date_arithmetic_handles_month_ends() -> None:
    assert birth_date(None, 1, "years", date(2028, 2, 29)) == (date(2027, 2, 28), True)
    assert birth_date(None, 1, "months", date(2026, 3, 31)) == (date(2026, 2, 28), True)
    assert birth_date(None, 10, "days", date(2026, 12, 2)) == (date(2026, 11, 22), True)


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"date_of_birth": "2099-01-01"}, "dob_in_future"),
        ({"age_value": 30}, "validation_error"),  # birth date AND age: which one?
        ({"date_of_birth": None}, "validation_error"),  # neither
        ({"phone": "12"}, "phone_invalid"),
        ({"sex": "X"}, "validation_error"),
    ],
)
def test_registration_refuses_what_makes_no_sense(
    client: TestClient, desk: dict[str, str], body: dict[str, object], code: str
) -> None:
    response = _register(client, desk, **body)
    assert response.status_code == 422
    assert response.json()["code"] == code


@pytest.mark.parametrize("role", ["manager", "lab_scientist", "chief_scientist"])
def test_only_front_desk_registers(
    client: TestClient, db: Connection, lab: UUID, role: str
) -> None:
    headers = _as(db, lab, role, f"{role}@demo-lab.example")
    assert _register(client, headers).json()["code"] == "not_allowed"


# ── Duplicates (FLOWS §3) ────────────────────────────────────────────────
def test_same_name_and_birth_date_is_flagged_until_confirmed(
    client: TestClient, db: Connection, desk: dict[str, str]
) -> None:
    _register(client, desk)
    again = _register(client, desk, surname="EZE", phone=None)
    assert again.status_code == 409
    assert again.json()["code"] == "possible_duplicate"

    matches = client.post(
        "/v1/patients/duplicates",
        json={"surname": "eze", "other_names": "chidinma grace", "date_of_birth": "1990-04-12"},
        headers=desk,
    ).json()
    assert [m["surname"] for m in matches] == ["Eze"]

    confirmed = _register(client, desk, surname="EZE", phone=None, confirm_new=True)
    assert confirmed.status_code == 200
    entry = db.execute(text("SELECT after FROM audit_log ORDER BY at DESC LIMIT 1")).scalar()
    assert entry == {"confirmed_not_duplicate": True}


def test_the_same_phone_typed_differently_is_a_possible_duplicate(
    client: TestClient, desk: dict[str, str]
) -> None:
    _register(client, desk)
    other = _register(
        client, desk, surname="Okafor", other_names="Ngozi", phone="+234 (803) 123-4567"
    )
    assert other.json()["code"] == "possible_duplicate"


def test_a_hospital_number_belongs_to_one_patient(client: TestClient, desk: dict[str, str]) -> None:
    _register(client, desk, hospital_no="TVN-0042")
    response = _register(
        client, desk, surname="Bello", other_names="Musa", phone=None, hospital_no="TVN-0042"
    )
    assert response.status_code == 409
    assert response.json()["field"] == "hospital_no"


# ── Search ───────────────────────────────────────────────────────────────
@pytest.fixture
def patients(client: TestClient, desk: dict[str, str]) -> None:
    for surname, others, phone, hosp in [
        ("Eze", "Chidinma Grace", "08031234567", "TVN-0001"),
        ("Ezeh", "Kelechi", "08099990000", None),
        ("Adeyemi", "Ifeoma", "07011112222", "TVN-0002"),
        ("Okafor", "Ngozi", None, None),
    ]:
        assert (
            _register(
                client,
                desk,
                surname=surname,
                other_names=others,
                phone=phone,
                hospital_no=hosp,
                date_of_birth="1985-01-01",
            ).status_code
            == 200
        )


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("eze", {"Eze Chidinma Grace", "Ezeh Kelechi"}),  # part of a name, any case
        ("chidinma", {"Eze Chidinma Grace"}),  # other names count too
        ("adeyemmi", {"Adeyemi Ifeoma"}),  # a typo
        ("ifeoma adeyemi", {"Adeyemi Ifeoma"}),  # names in another order
        ("0803 123", {"Eze Chidinma Grace"}),  # the start of a phone, as typed
        ("+2347011112222", {"Adeyemi Ifeoma"}),
        ("tvn-0002", {"Adeyemi Ifeoma"}),  # hospital number, any case
    ],
)
def test_search_forgives_typos_and_formats(
    client: TestClient, desk: dict[str, str], patients: None, query: str, expected: set[str]
) -> None:
    assert expected <= set(_search(client, desk, query))


def test_search_results_put_the_best_match_first(
    client: TestClient, desk: dict[str, str], patients: None
) -> None:
    assert _search(client, desk, "ezeh")[0] == "Ezeh Kelechi"


def test_scientists_can_find_patients_too(
    client: TestClient, db: Connection, lab: UUID, patients: None
) -> None:
    headers = _as(db, lab, "lab_scientist", "tunde@demo-lab.example")
    assert "Okafor Ngozi" in _search(client, headers, "okafor")


def test_another_labs_patients_are_never_found(
    client: TestClient, db: Connection, desk: dict[str, str], patients: None
) -> None:
    other = make_lab(db, "other")
    theirs = _as(db, other, "front_desk", "x@other.example")
    assert _search(client, theirs, "eze") == []
    someone = client.post("/v1/patients/search", json={"query": "eze"}, headers=desk).json()[0]
    assert client.get(f"/v1/patients/{someone['id']}", headers=theirs).status_code == 404


def test_search_needs_two_characters_and_never_uses_the_url(
    client: TestClient, desk: dict[str, str]
) -> None:
    assert client.post("/v1/patients/search", json={"query": "e"}, headers=desk).status_code == 422
    # There is no GET search: a name in a URL would end up in logs and history.
    # (`search` is read as a patient id here, and refused as not being one.)
    response = client.get("/v1/patients/search?query=eze", headers=desk)
    assert response.status_code == 422
    assert "eze" not in response.text.lower()


# ── Correcting details ───────────────────────────────────────────────────
def test_corrections_are_audited_with_before_and_after(
    client: TestClient, db: Connection, desk: dict[str, str]
) -> None:
    patient = _register(client, desk, date_of_birth=None, age_value=40).json()

    response = client.patch(
        f"/v1/patients/{patient['id']}",
        json={"sex": "M", "date_of_birth": "1986-07-01"},
        headers=desk,
    )

    body = response.json()
    assert (body["sex"], body["date_of_birth"], body["dob_estimated"]) == ("M", "1986-07-01", False)
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'patient.updated'")
    ).one()
    assert entry.before["sex"] == "F"
    assert entry.after == {"sex": "M", "date_of_birth": "1986-07-01", "dob_estimated": False}


def test_recent_patients_list_newest_first(
    client: TestClient, desk: dict[str, str], patients: None
) -> None:
    recent = client.get("/v1/patients/recent", headers=desk).json()
    assert recent[0]["surname"] == "Okafor"
