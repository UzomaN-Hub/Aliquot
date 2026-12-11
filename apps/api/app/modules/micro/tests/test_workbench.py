"""The microbiology workbench (decision 057): work recorded over days, each save a new
version that is never changed, for the section's own scientists, then off to
verification once every culture is read."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _as,
    captured,
    lab,
    people,
)
from app.testing import enable_sections

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def _send(client: TestClient, method: str, url: str, who: dict[str, str], body: Any = None) -> Any:
    return client.request(method, url, json=body, headers={**who, "Idempotency-Key": str(uuid4())})


@pytest.fixture
def micro(
    client: TestClient, db: Connection, lab: UUID, people: dict[str, dict[str, str]]
) -> dict[str, Any]:
    """A urine M/C/S sample, received at the Microbiology bench."""
    enable_sections(db, lab, "microbiology")
    scientist = _as(db, lab, "lab_scientist", "micro@demo.example", "microbiology")
    chief = _as(db, lab, "chief_scientist", "micro-chief@demo.example", "microbiology")
    manager, desk = people["manager"], people["desk"]
    _send(client, "POST", "/v1/catalogue/defaults", manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    umcs = tests["UMCS"]["id"]
    _send(client, "PATCH", f"/v1/catalogue/tests/{umcs}", manager, {"price_kobo": 300_000})
    patient = _send(
        client,
        "POST",
        "/v1/patients",
        desk,
        {"surname": "Ade", "other_names": "Bola", "sex": "F", "date_of_birth": "1990-01-01"},
    ).json()["id"]
    made = _send(
        client, "POST", "/v1/requests", desk, {"patient_id": patient, "test_ids": [umcs]}
    ).json()
    _send(
        client,
        "POST",
        f"/v1/requests/{made['id']}/payment",
        desk,
        {"method": "cash", "amount_kobo": made["amount_kobo"]},
    )
    sample = made["containers"][0]["id"]
    _send(client, "POST", f"/v1/samples/{sample}/collect", desk, {})
    _send(client, "POST", f"/v1/samples/{sample}/receive", scientist)
    return {"sample": sample, "test": umcs, "scientist": scientist, "chief": chief}


DAY_ONE = {
    "macroscopy": {"appearance": "Turbid"},
    "microscopy": {"pus_cells": "20-25 /HPF", "red_cells": "2-4 /HPF", "yeast_cells": "Not seen"},
    "gram_stain": [{"reaction": "neg", "shape": "bacilli", "amount": "many"}],
    "culture": {"media": ["CLED", "Blood agar"], "incubated_hours": 0},
}


def _save(
    client: TestClient, m: dict[str, Any], work: Any, expected: int, who: str = "scientist"
) -> Any:
    return _send(
        client,
        "PUT",
        f"/v1/micro/samples/{m['sample']}/tests/{m['test']}",
        m[who],
        {"work": work, "expected_version": expected},
    )


def test_a_day_ones_work_is_saved_as_version_one(
    client: TestClient, db: Connection, micro: dict[str, Any]
) -> None:
    empty = client.get(f"/v1/micro/samples/{micro['sample']}", headers=micro["scientist"]).json()
    assert empty["patient_name"] == "ADE, Bola"
    assert [(t["code"], t["version"]) for t in empty["tests"]] == [("UMCS", 0)]

    saved = _save(client, micro, DAY_ONE, 0)

    assert saved.status_code == 200, saved.text
    test = saved.json()["tests"][0]
    assert (test["version"], test["stage"]) == (1, "microscopy")
    assert test["work"]["microscopy"]["pus_cells"] == "20-25 /HPF"
    assert test["history"][0]["entered_by"]  # a person's name
    assert saved.json()["status"] == "in_progress"
    after = db.execute(
        text("SELECT after FROM audit_log WHERE action = 'micro_work.saved'")
    ).scalar_one()
    assert (after["test"], after["version"], after["stage"]) == ("UMCS", 1, "microscopy")


def test_nobody_overwrites_a_colleagues_reading_unseen(
    client: TestClient, micro: dict[str, Any]
) -> None:
    _save(client, micro, DAY_ONE, 0)
    stale = _save(client, micro, DAY_ONE | {"comment": "Mine"}, 0, who="chief")
    assert (stale.status_code, stale.json()["code"]) == (409, "changed")


def test_reading_the_plates_then_sending_for_verification(
    client: TestClient, micro: dict[str, Any]
) -> None:
    ready_url = f"/v1/micro/samples/{micro['sample']}/ready"
    _save(client, micro, DAY_ONE, 0)
    early = _send(client, "POST", ready_url, micro["scientist"])
    assert (early.status_code, early.json()["code"]) == (409, "culture_not_read")

    read = DAY_ONE | {"culture": {"result": "no_growth", "media": ["CLED"], "incubated_hours": 48}}
    day_two = _save(client, micro, read, 1).json()
    assert [(t["version"], t["stage"]) for t in day_two["tests"]] == [(2, "culture")]
    assert [h["version"] for h in day_two["tests"][0]["history"]] == [2, 1]  # newest first

    done = _send(client, "POST", ready_url, micro["scientist"])
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "resulted"


def test_only_the_sections_scientists_work_on_it(
    client: TestClient, micro: dict[str, Any], people: dict[str, dict[str, str]]
) -> None:
    for who in ("chem", "desk", "manager"):
        assert (
            client.get(f"/v1/micro/samples/{micro['sample']}", headers=people[who]).status_code
            == 403
        )


def test_the_worksheet_is_checked(client: TestClient, micro: dict[str, Any]) -> None:
    bad_gram = DAY_ONE | {
        "gram_stain": [{"reaction": "purple", "shape": "bacilli", "amount": "many"}]
    }
    assert _save(client, micro, bad_gram, 0).status_code == 422
    too_long = DAY_ONE | {"microscopy": {"pus_cells": "x" * 121}}
    assert _save(client, micro, too_long, 0).status_code == 422


def test_saved_versions_can_never_be_changed(
    client: TestClient, app_db: Connection, lab: UUID, micro: dict[str, Any]
) -> None:
    """The app role may only add versions: the database refuses an edit or a delete."""
    _save(client, micro, DAY_ONE, 0)
    app_db.execute(text("SELECT set_config('app.current_lab_id', :id, true)"), {"id": str(lab)})
    with pytest.raises(DBAPIError, match="permission denied"):
        app_db.execute(text("UPDATE micro_versions SET work = '{}'::jsonb"))
