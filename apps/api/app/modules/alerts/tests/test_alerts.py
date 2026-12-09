"""Critical value alerts (FLOWS §6, decision 045): a critical result opens an alert as
it is saved, climbs a level when nobody acknowledges it in time, stops when someone
does, and is withdrawn if the value is corrected. Chief Scientists of the section and
the Manager see them; nobody else does."""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.alerts import service as alerts
from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    captured,
    lab,
    people,
)

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    return asyncio.run(coroutine, **options)


def _alerts(client: TestClient, headers: dict[str, str]) -> Any:
    return client.get("/v1/alerts", headers=headers)


@pytest.fixture
def critical(client: TestClient, people: dict[str, dict[str, str]]) -> str:
    """Potassium 6.5 (CH) entered at the bench, not yet verified."""
    return _released(client, people, potassium="6.5", release=False)


def test_a_critical_value_opens_an_alert_for_the_sections_chief(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], critical: str
) -> None:
    chief = _alerts(client, people["chief"]).json()

    [alert] = chief["open"]
    assert (alert["parameter"], alert["value"], alert["flag"]) == ("Potassium", "6.5", "CH")
    assert alert["patient_name"] == "O'BRIEN, Ada"
    assert alert["level"] == 2  # no messaging yet: straight to the Chief Scientists
    assert alert["next_escalation_at"] is not None
    assert chief["needs_you"] == 1

    manager = _alerts(client, people["manager"]).json()
    assert len(manager["open"]) == 1
    assert manager["needs_you"] == 0  # reaches the Manager only at level 3
    assert _alerts(client, people["haem_chief"]).json()["open"] == []
    for who in ("chem", "desk"):
        assert _alerts(client, people[who]).status_code == 403

    events = db.execute(text("SELECT event_type FROM outbox")).scalars().all()
    assert "alerts.raised" in events
    raised = db.execute(text("SELECT after FROM audit_log WHERE action = 'alert.raised'")).one()
    assert raised.after["parameter"] == "K"


def test_a_corrected_value_withdraws_the_alert_and_a_repeat_save_adds_none(
    client: TestClient, people: dict[str, dict[str, str]], critical: str
) -> None:
    sheet = client.get(f"/v1/results/sample/{critical}", headers=people["chem"]).json()
    test = sheet["tests"][0]
    k = next(p for p in test["parameters"] if p["code"] == "K")

    def save(value: str) -> None:
        saved = client.put(
            f"/v1/results/sample/{critical}",
            json={
                "tests": [
                    {"test_id": test["id"], "values": [{"parameter_id": k["id"], "value": value}]}
                ]
            },
            headers=people["chem"],
        )
        assert saved.status_code == 200, saved.text

    save("6.5")  # unchanged: no new version, no second alert
    assert len(_alerts(client, people["chief"]).json()["open"]) == 1

    save("4.2")  # haemolysis ruled out on re-run
    body = _alerts(client, people["chief"]).json()
    assert body["open"] == []
    assert [a["status"] for a in body["recent"]] == ["withdrawn"]


def test_unacknowledged_alerts_climb_to_the_manager_then_stop(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], critical: str
) -> None:
    assert _run(alerts.escalate_due()) == 0  # not due yet

    db.execute(text("UPDATE critical_alerts SET next_escalation_at = now() - interval '1 second'"))
    assert _run(alerts.escalate_due()) == 1

    [alert] = _alerts(client, people["manager"]).json()["open"]
    assert (alert["level"], alert["next_escalation_at"]) == (3, None)  # the top: no further
    assert _alerts(client, people["manager"]).json()["needs_you"] == 1
    assert _run(alerts.escalate_due()) == 0
    actor = db.execute(
        text("SELECT actor_type FROM audit_log WHERE action = 'alert.escalated'")
    ).scalar_one()
    assert actor == "system"


def test_acknowledging_stops_it_with_who_and_how(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]], critical: str
) -> None:
    alert_id = _alerts(client, people["chief"]).json()["open"][0]["id"]
    path = f"/v1/alerts/{alert_id}/acknowledge"
    body = {"how": "Phoned Dr Adeyemi at 10:42; repeat sample requested"}

    assert client.post(path, json=body, headers=people["haem_chief"]).status_code == 404
    headers = {**people["chief"], "Idempotency-Key": str(uuid4())}
    done = client.post(path, json=body, headers=headers)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "acknowledged"
    assert done.json()["acknowledged_how"].startswith("Phoned Dr Adeyemi")
    assert client.post(path, json=body, headers=headers).status_code == 200  # a retry
    again = client.post(path, json=body, headers=people["manager"])
    assert (again.status_code, again.json()["code"]) == (409, "alert_closed")

    listed = _alerts(client, people["chief"]).json()
    assert listed["open"] == [] and listed["needs_you"] == 0
    assert listed["recent"][0]["acknowledged_by"]
    db.execute(text("UPDATE critical_alerts SET next_escalation_at = NULL"))
    assert _run(alerts.escalate_due()) == 0  # acknowledged alerts never climb


def test_the_app_cannot_rewrite_an_alert(
    app_db: Connection, people: dict[str, dict[str, str]], critical: str
) -> None:
    from sqlalchemy.exc import ProgrammingError

    for statement in (
        "UPDATE critical_alerts SET result_id = gen_random_uuid()",
        "DELETE FROM critical_alerts",
    ):
        with pytest.raises(ProgrammingError, match="permission denied"):
            app_db.execute(text(statement))
        app_db.rollback()
