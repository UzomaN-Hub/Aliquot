"""Organisms and sensitivities on the worksheet (decision 058): the lab's own organisms
and antibiotics, names copied in by the server, S/I/R read before verification."""

from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from app.modules.delivery.tests.test_reports import captured, lab, people
from app.modules.micro.tests.test_workbench import DAY_ONE, _save, _send, micro

__all__ = ["captured", "lab", "micro", "people"]  # fixtures used by name below


def _lists(client: TestClient, people: dict[str, dict[str, str]]) -> dict[str, Any]:
    _send(client, "POST", "/v1/micro/lists/defaults", people["manager"])
    lists = client.get("/v1/micro/lists", headers=people["manager"]).json()
    return {
        "ecoli": next(o["id"] for o in lists["organisms"] if o["name"] == "Escherichia coli"),
        "ab": {a["name"]: a["id"] for a in lists["antibiotics"]},
    }


def _grew(isolates: list[dict[str, Any]]) -> dict[str, Any]:
    return DAY_ONE | {"culture": {"result": "growth", "incubated_hours": 24}, "isolates": isolates}


def test_an_organism_and_its_sensitivities_are_saved_with_the_labs_names(
    client: TestClient, micro: dict[str, Any], people: dict[str, dict[str, str]]
) -> None:
    lists = _lists(client, people)
    isolate = {
        "organism_id": lists["ecoli"],
        "organism": "Something else entirely",  # the browser's name is ignored
        "growth": "heavy",
        "colony_count": ">10^5 CFU/mL",
        "panel": "Urine, Gram-negative",
        "susceptibilities": [
            {"antibiotic_id": lists["ab"]["Nitrofurantoin"], "result": "S", "zone_mm": 22},
            {"antibiotic_id": lists["ab"]["Ciprofloxacin"], "result": "R"},
        ],
    }

    saved = _save(client, micro, _grew([isolate]), 0)

    assert saved.status_code == 200, saved.text
    test = saved.json()["tests"][0]
    assert test["stage"] == "sensitivity"
    stored = test["work"]["isolates"][0]
    assert (stored["organism"], stored["gram"]) == ("Escherichia coli", "neg")
    assert [(s["antibiotic"], s["result"]) for s in stored["susceptibilities"]] == [
        ("Nitrofurantoin", "S"),
        ("Ciprofloxacin", "R"),
    ]


def test_only_the_labs_own_organisms_and_antibiotics(
    client: TestClient, micro: dict[str, Any], people: dict[str, dict[str, str]]
) -> None:
    lists = _lists(client, people)
    stranger = {"organism_id": str(uuid4()), "growth": "heavy"}
    assert _save(client, micro, _grew([stranger]), 0).json()["code"] == "unknown_organism"

    cipro = lists["ab"]["Ciprofloxacin"]
    twice = {
        "organism_id": lists["ecoli"],
        "growth": "heavy",
        "susceptibilities": [{"antibiotic_id": cipro}, {"antibiotic_id": cipro}],
    }
    assert _save(client, micro, _grew([twice]), 0).json()["code"] == "antibiotic_twice"

    no_growth = DAY_ONE | {
        "culture": {"result": "no_growth"},
        "isolates": [{"organism_id": lists["ecoli"], "growth": "heavy"}],
    }
    assert _save(client, micro, no_growth, 0).json()["code"] == "isolate_without_growth"


def test_verification_waits_for_the_organism_and_every_antibiotic(
    client: TestClient, micro: dict[str, Any], people: dict[str, dict[str, str]]
) -> None:
    lists = _lists(client, people)
    ready = f"/v1/micro/samples/{micro['sample']}/ready"

    _save(client, micro, _grew([]), 0)
    assert _send(client, "POST", ready, micro["scientist"]).json()["code"] == "no_organism"

    unread = {
        "organism_id": lists["ecoli"],
        "growth": "heavy",
        "susceptibilities": [
            {"antibiotic_id": lists["ab"]["Gentamicin"], "result": "S"},
            {"antibiotic_id": lists["ab"]["Meropenem"]},
        ],
    }
    _save(client, micro, _grew([unread]), 1)
    blocked = _send(client, "POST", ready, micro["scientist"]).json()
    assert blocked["code"] == "sensitivity_not_read"
    assert "Meropenem" in blocked["message"]

    unread["susceptibilities"][1]["result"] = "S"
    _save(client, micro, _grew([unread]), 2)
    assert _send(client, "POST", ready, micro["scientist"]).json()["status"] == "resulted"


def test_mixed_growth_may_go_without_an_organism(client: TestClient, micro: dict[str, Any]) -> None:
    """e.g. "Mixed growth of three or more organisms: likely contamination"."""
    _save(client, micro, DAY_ONE | {"culture": {"result": "mixed_growth"}}, 0)
    done = _send(client, "POST", f"/v1/micro/samples/{micro['sample']}/ready", micro["scientist"])
    assert done.json()["status"] == "resulted"
