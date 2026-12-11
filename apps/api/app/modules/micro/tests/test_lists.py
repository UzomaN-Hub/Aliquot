"""The lab's own microbiology lists (decision 056): organisms, antibiotics and panels.
Defaults are a starting point; the Manager owns them; scientists read them; nothing is
deleted; every change is audited."""

from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.modules.delivery.tests.test_reports import (  # shared set-up
    _as,
    captured,
    lab,
    people,
)
from app.modules.micro import defaults
from app.testing import enable_sections

__all__ = ["captured", "lab", "people"]  # fixtures used by name below


def _send(client: TestClient, method: str, url: str, who: dict[str, str], body: Any = None) -> Any:
    headers = {**who, "Idempotency-Key": str(uuid4())}
    return client.request(method, url, json=body, headers=headers)


def test_defaults_load_once_and_scientists_can_read_them(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    manager = people["manager"]
    first = _send(client, "POST", "/v1/micro/lists/defaults", manager).json()
    assert first == {
        "organisms": len(defaults.ORGANISMS),
        "antibiotics": len(defaults.ANTIBIOTICS),
        "panels": len(defaults.PANELS),
    }
    again = _send(client, "POST", "/v1/micro/lists/defaults", manager).json()
    assert again == {"organisms": 0, "antibiotics": 0, "panels": 0}  # safe to repeat

    lists = client.get("/v1/micro/lists", headers=people["chem"]).json()  # a scientist reads
    urine = next(p for p in lists["panels"] if p["name"] == "Urine, Gram-negative")
    names = {a["id"]: a["name"] for a in lists["antibiotics"]}
    assert [names[a] for a in urine["antibiotic_ids"]][:3] == [
        "Ampicillin",
        "Amoxicillin-clavulanate",
        "Cefuroxime",
    ]
    assert client.get("/v1/micro/lists", headers=people["desk"]).status_code == 403
    assert _send(client, "POST", "/v1/micro/lists/defaults", people["chief"]).status_code == 403
    loaded = db.execute(text("SELECT count(*) FROM audit_log WHERE action = 'micro.lists_loaded'"))
    assert loaded.scalar() == 1  # the repeat changed nothing, so wrote nothing


def test_organisms_are_added_renamed_and_retired_never_deleted(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    manager = people["manager"]
    made = _send(
        client, "POST", "/v1/micro/organisms", manager, {"name": "Vibrio cholerae", "gram": "neg"}
    )
    assert made.status_code == 200, made.text
    organism = made.json()

    taken = _send(
        client, "POST", "/v1/micro/organisms", manager, {"name": "VIBRIO CHOLERAE", "gram": "neg"}
    )
    assert (taken.status_code, taken.json()["code"]) == (409, "name_taken")  # case ignored

    retired = _send(
        client, "PATCH", f"/v1/micro/organisms/{organism['id']}", manager, {"active": False}
    ).json()
    assert retired["active"] is False
    assert organism["id"] in [
        o["id"] for o in client.get("/v1/micro/lists", headers=manager).json()["organisms"]
    ]
    before, after = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'micro.organism_updated'")
    ).one()
    assert (before["active"], after["active"]) == (True, False)
    assert before["name"] == "Vibrio cholerae"  # the audit says which organism

    for who in ("chief", "chem", "desk"):
        assert (
            _send(
                client, "POST", "/v1/micro/organisms", people[who], {"name": "X y", "gram": "pos"}
            )
        ).status_code == 403


def test_a_panel_holds_the_labs_own_antibiotics_in_bench_order(
    client: TestClient, db: Connection, people: dict[str, dict[str, str]]
) -> None:
    manager = people["manager"]
    a = _send(
        client,
        "POST",
        "/v1/micro/antibiotics",
        manager,
        {"name": "Cefixime", "drug_class": "Cephalosporins"},
    ).json()
    b = _send(
        client,
        "POST",
        "/v1/micro/antibiotics",
        manager,
        {"name": "Ofloxacin", "drug_class": "Fluoroquinolones"},
    ).json()

    panel = _send(
        client,
        "POST",
        "/v1/micro/panels",
        manager,
        {"name": "Typhoid", "antibiotic_ids": [b["id"], a["id"], b["id"]]},
    ).json()
    assert panel["antibiotic_ids"] == [b["id"], a["id"]]  # in order, each once

    stranger = _send(
        client,
        "PUT",
        f"/v1/micro/panels/{panel['id']}",
        manager,
        {"name": "Typhoid", "antibiotic_ids": [str(uuid4())]},
    )
    assert (stranger.status_code, stranger.json()["code"]) == (422, "unknown_antibiotic")

    changed = _send(
        client,
        "PUT",
        f"/v1/micro/panels/{panel['id']}",
        manager,
        {"name": "Enteric fever", "antibiotic_ids": [a["id"]]},
    ).json()
    assert (changed["name"], changed["antibiotic_ids"]) == ("Enteric fever", [a["id"]])
    before, after = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'micro.panel_updated'")
    ).one()
    assert before["antibiotics"] == ["Ofloxacin", "Cefixime"]  # names, not ids
    assert after["antibiotics"] == ["Cefixime"]


def test_microbiology_samples_never_go_to_the_value_grid(
    client: TestClient, db: Connection, lab: UUID, people: dict[str, dict[str, str]]
) -> None:
    """A culture is staged work over days, not a grid of values: the value grid refuses
    a microbiology sample (it goes to the microbiology workbench)."""
    enable_sections(db, lab, "microbiology")
    micro = _as(db, lab, "lab_scientist", "micro@demo.example", "microbiology")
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
    sample = made["containers"][0]
    assert sample["barcode"].endswith("-MB1")  # Microbiology's own label
    _send(
        client,
        "POST",
        f"/v1/requests/{made['id']}/payment",
        desk,
        {"method": "cash", "amount_kobo": made["amount_kobo"]},
    )
    _send(client, "POST", f"/v1/samples/{sample['id']}/collect", desk, {})
    assert _send(client, "POST", f"/v1/samples/{sample['id']}/receive", micro).status_code == 200

    grid = client.get(f"/v1/results/sample/{sample['id']}", headers=micro)
    assert (grid.status_code, grid.json()["code"]) == (409, "micro_workbench")
