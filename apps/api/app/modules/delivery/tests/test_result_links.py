"""Patient result links (FLOWS §7, decision 043): made by Front Desk or the Manager for
a released sample, opened with the last 4 digits of the patient's phone, 48 hours,
5 wrong tries pause it for 30 minutes and 10 stop it. Only the token's hash is stored,
and every try is audited.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    _work,
    captured,
    lab,
    people,
)

__all__ = ["captured", "lab", "people"]  # fixtures used by name below

PHONE = "2348030001234"  # fictional
P = "/v1/public/result-links"


def _link(client: TestClient, people: dict[str, dict[str, str]], sample_id: str) -> str:
    made = client.post(
        f"/v1/reports/sample/{sample_id}/patient-link",
        headers={**people["desk"], "Idempotency-Key": "k-" + sample_id},
    )
    assert made.status_code == 200, made.text
    url: str = made.json()["url"]
    assert "/r#" in url  # the token rides after #, so no server ever logs it
    return url.split("#", 1)[1]


def _open(client: TestClient, token: str, digits: str) -> Any:
    return client.post(f"{P}/open", json={"token": token, "digits": digits})


@pytest.fixture
def released(client: TestClient, people: dict[str, dict[str, str]]) -> str:
    return _released(client, people, potassium="6.5", phone=PHONE)


def test_front_desk_makes_a_48_hour_link_and_only_its_hash_is_kept(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], released: str
) -> None:
    before = datetime.now(UTC)
    token = _link(client, people, released)

    row = db.execute(text("SELECT token_hash, expires_at FROM result_links")).one()
    assert token not in row.token_hash and len(row.token_hash) == 64
    assert (
        timedelta(hours=47, minutes=59) < row.expires_at - before < timedelta(hours=48, minutes=1)
    )
    audit = db.execute(text("SELECT after FROM audit_log WHERE action = 'result_link.created'"))
    assert audit.one().after["replaced"] == 0


def test_only_front_desk_and_the_manager_make_links_for_released_samples(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    unreleased = _released(client, people, potassium="4.2", release=False, phone=PHONE)
    path = f"/v1/reports/sample/{unreleased}/patient-link"
    assert client.post(path, headers=people["desk"]).json()["code"] == "not_released"
    for who in ("chem", "chief"):
        assert client.post(path, headers=people[who]).status_code == 403


def test_a_patient_without_a_phone_gets_no_link(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    sample_id = _released(client, people, potassium="4.2")
    made = client.post(f"/v1/reports/sample/{sample_id}/patient-link", headers=people["manager"])
    assert (made.status_code, made.json()["code"]) == (422, "no_phone")


def test_the_right_digits_open_the_results(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    released: str,
    captured: list[str],
) -> None:
    token = _link(client, people, released)
    checked = client.post(f"{P}/check", json={"token": token}).json()
    assert checked["state"] == "ready"
    assert checked["lab"]["name"]
    assert "BRIEN" not in str(checked)  # nothing about the patient before the digits

    opened = _open(client, token, "1234")

    assert opened.status_code == 200, opened.text
    result = opened.json()["result"]
    assert result["patient_name"] == "O'BRIEN, Ada"
    potassium = next(r for r in result["tests"][0]["rows"] if r["name"] == "Potassium")
    assert (potassium["value"], potassium["flag"]) == ("6.5", "CH")
    assert result["report_ready"] is False  # the worker hasn't run yet
    assert db.execute(text("SELECT first_opened_at FROM result_links")).scalar() is not None

    # Download: needs the grant, waits for the worker, then is audited.
    grant = opened.json()["grant"]
    assert client.post(f"{P}/pdf", json={"grant": grant}).json()["code"] == "report_not_ready"
    _work(lab)
    pdf = client.post(f"{P}/pdf", json={"grant": grant})
    assert pdf.status_code == 200
    assert pdf.headers["content-disposition"].startswith('attachment; filename="result-')
    assert pdf.content.startswith(b"%PDF")
    actors = (
        db.execute(
            text(
                "SELECT actor_type FROM audit_log "
                "WHERE action IN ('result_link.opened', 'report.opened')"
            )
        )
        .scalars()
        .all()
    )
    assert actors == ["patient_link", "patient_link"]
    bad = client.post(f"{P}/pdf", json={"grant": "x" * 40})
    assert bad.json()["code"] == "grant_expired"


def test_wrong_digits_pause_the_link_then_stop_it(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], released: str
) -> None:
    token = _link(client, people, released)

    first = _open(client, token, "0000")
    assert (first.status_code, first.json()["code"]) == (401, "wrong_digits")
    assert "4 tries left" in first.json()["message"]
    for _ in range(3):
        _open(client, token, "0000")
    fifth = _open(client, token, "0000")
    assert (fifth.status_code, fifth.json()["code"]) == (423, "link_locked")
    # Even the right digits wait out the pause.
    assert _open(client, token, "1234").json()["code"] == "link_locked"
    assert client.post(f"{P}/check", json={"token": token}).json()["state"] == "locked"

    db.execute(text("UPDATE result_links SET locked_until = now() - interval '1 second'"))
    for _ in range(4):
        _open(client, token, "0000")
    tenth = _open(client, token, "0000")
    assert (tenth.status_code, tenth.json()["code"]) == (410, "link_blocked")
    assert _open(client, token, "1234").json()["code"] == "link_blocked"
    assert client.post(f"{P}/check", json={"token": token}).json()["state"] == "blocked"
    tries = db.execute(
        text(
            "SELECT count(*) FROM audit_log "
            "WHERE action LIKE 'result_link.%' AND actor_type = 'patient_link'"
        )
    ).scalar()
    assert tries == 10  # every wrong try is on record


def test_expired_replaced_unknown_and_suspended(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    released: str,
) -> None:
    old = _link(client, people, released)
    new = _link(client, people, released)  # e.g. the patient asked for a fresh one
    assert _open(client, old, "1234").json()["code"] == "link_replaced"
    assert _open(client, new, "1234").status_code == 200

    db.execute(
        text(
            "UPDATE result_links SET expires_at = now() - interval '1 second', "
            "created_at = now() - interval '2 days'"
        )
    )
    assert _open(client, new, "1234").json()["code"] == "link_expired"

    assert _open(client, "unknown-token-of-enough-length", "1234").status_code == 404

    newest = _link(client, people, released)
    db.execute(
        text("UPDATE labs SET status = 'suspended', suspended_at = now() WHERE id = :id"),
        {"id": lab},
    )
    assert _open(client, newest, "1234").json()["code"] == "lab_unavailable"


def test_the_link_comes_with_a_message_for_the_labs_own_whatsapp(
    client: TestClient, people: dict[str, dict[str, str]], released: str
) -> None:
    """Decision 061: Front Desk sends it from the lab's WhatsApp. The message carries the
    link and how to open it, never a result."""
    made = client.post(
        f"/v1/reports/sample/{released}/patient-link",
        headers={**people["desk"], "Idempotency-Key": str(uuid4())},
    ).json()
    assert made["phone"] and made["phone"].isdigit()
    message = made["message"]
    assert message.startswith("Hello Ada, your results from ")
    assert made["url"] in message
    assert "last 4 digits" in message and "works until" in message
    assert "6.5" not in message and "Potassium" not in message
