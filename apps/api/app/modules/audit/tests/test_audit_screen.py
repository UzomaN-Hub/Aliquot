"""The audit log screen (PAGES 34, ROLES "View audit log", decision 044): the Manager
sees the whole lab; a Chief Scientist sees results and samples of their own sections;
nobody else sees it. Newest first, 50 at a time, in plain words."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    captured,
    lab,
    people,
)

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def _audit(client: TestClient, headers: dict[str, str], **params: Any) -> Any:
    return client.get("/v1/audit", params=params, headers=headers)


def test_the_manager_sees_everything_in_plain_words(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="6.5")

    page = _audit(client, people["manager"]).json()

    whats = [i["what"] for i in page["items"]]
    assert "Verified and released results" in whats
    assert "Registered a patient" in whats
    assert "Loaded the default tests" in whats
    released = next(i for i in page["items"] if i["action"] == "result.released")
    assert released["who"] not in ("System", "Someone")  # a person, by name
    assert released["item"].endswith("-CP1")  # the sample's barcode
    # Details in sentences (decision 052): no raw data, no ids.
    details = [line for i in page["items"] for line in i["details"]]
    assert "Critical values: K" in released["details"]
    assert "Status: Results entered → Released" in details
    assert not any("{" in line or "_id" in line for line in details)
    newest_first = [i["at"] for i in page["items"]]
    assert newest_first == sorted(newest_first, reverse=True)

    results_only = _audit(client, people["manager"], area="results").json()["items"]
    assert {i["action"].split(".")[0] for i in results_only} <= {
        "result",
        "report",
        "result_link",
        "alert",
    }


def test_a_chief_scientist_sees_only_their_sections_samples(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="6.5")

    chem = _audit(client, people["chief"]).json()["items"]
    assert chem and all(i["entity"] == "sample" for i in chem)
    assert "Verified and released results" in [i["what"] for i in chem]
    # What was done, never what it replaced, and no IP addresses.
    assert all(i["ip"] is None for i in chem)
    assert not any("→" in line for i in chem for line in i["details"])
    assert _audit(client, people["haem_chief"]).json()["items"] == []  # other section
    assert _audit(client, people["chief"], area="staff").status_code == 403
    for who in ("chem", "desk"):
        assert _audit(client, people[who]).status_code == 403


def test_pages_of_fifty_follow_on_without_gaps(
    client: TestClient, db: Connection, lab: UUID, people: dict[str, dict[str, str]]
) -> None:
    start = datetime.now(UTC) - timedelta(days=1)
    for n in range(120):
        db.execute(
            text(
                "INSERT INTO audit_log (id, at, lab_id, actor_type, action, entity, ip) "
                "VALUES (:id, :at, :lab, 'system', 'catalogue.test_updated', 'test', '10.0.0.7')"
            ),
            {"id": uuid4(), "at": start + timedelta(minutes=n), "lab": lab},
        )
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        params = {"area": "catalogue", **({"cursor": cursor} if cursor else {})}
        page = _audit(client, people["manager"], **params).json()
        seen += [i["id"] for i in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if not cursor:
            break
    catalogue_rows = db.execute(
        text("SELECT count(*) FROM audit_log WHERE action LIKE 'catalogue.%'")
    ).scalar()
    assert len(seen) == len(set(seen)) == catalogue_rows  # every row once, none twice
    first = _audit(client, people["manager"], area="catalogue").json()["items"][0]
    assert first["ip"] == "10.0.0.7"  # the Manager sees where it came from
    assert pages == -(-catalogue_rows // 50)


def test_filters_by_barcode_date_and_person(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    sample_id = _released(client, people, potassium="4.2")
    barcode = db.execute(
        text("SELECT barcode FROM samples WHERE id = :id"), {"id": sample_id}
    ).scalar_one()

    by_sample = _audit(client, people["manager"], barcode=barcode).json()["items"]
    assert by_sample and {i["item"] for i in by_sample} == {barcode}
    assert _audit(client, people["manager"], barcode="000000-0000-CP9").json()["items"] == []

    tomorrow = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
    assert _audit(client, people["manager"], date_from=tomorrow).json()["items"] == []

    chief_id = db.execute(
        text("SELECT id FROM users WHERE email = 'amaka@demo-lab.example'")
    ).scalar_one()
    mine = _audit(client, people["manager"], person=str(chief_id)).json()["items"]
    assert mine and len({i["who"] for i in mine}) == 1  # one person's actions only
    assert "Verified and released results" in [i["what"] for i in mine]


def test_critical_alerts_are_in_the_results_area_for_chief_scientists(
    client: TestClient, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="6.5")  # critical: an alert is raised
    chief = _audit(client, people["chief"], area="results").json()["items"]
    assert "Critical alert raised" in [i["what"] for i in chief]
