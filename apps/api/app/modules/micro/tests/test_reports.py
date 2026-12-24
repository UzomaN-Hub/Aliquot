"""Microbiology reports (decision 059): a preliminary report while the culture grows,
the final report once verified (which locks the work), amendments with a reason, and
the PDF the worker makes for each."""

import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.config import get_settings
from app.modules.delivery import pdf
from app.modules.delivery.tests.test_reports import _work, captured, lab, people
from app.modules.micro.tests.test_sensitivity import _grew, _lists
from app.modules.micro.tests.test_workbench import DAY_ONE, _save, _send, micro

__all__ = ["captured", "lab", "micro", "people"]  # fixtures used by name below


def _url(m: dict[str, Any], action: str) -> str:
    return f"/v1/micro/samples/{m['sample']}/{action}"


def _ready_with_ecoli(
    client: TestClient, m: dict[str, Any], people: dict[str, dict[str, str]]
) -> dict[str, Any]:
    lists = _lists(client, people)
    isolate = {
        "organism_id": lists["ecoli"],
        "growth": "heavy",
        "colony_count": ">10^5 CFU/mL",
        "susceptibilities": [
            {"antibiotic_id": lists["ab"]["Nitrofurantoin"], "result": "S", "zone_mm": 22},
            {"antibiotic_id": lists["ab"]["Ciprofloxacin"], "result": "R", "zone_mm": 12},
        ],
    }
    work = _grew([isolate]) | {"comment": "Treat according to sensitivity."}
    assert _save(client, m, work, 0).status_code == 200
    assert _send(client, "POST", _url(m, "ready"), m["scientist"]).status_code == 200
    return work


def test_a_preliminary_report_while_the_culture_grows(
    client: TestClient,
    db: Connection,
    lab: Any,
    micro: dict[str, Any],
    captured: list[str],
) -> None:
    _save(client, micro, DAY_ONE, 0)
    assert _send(client, "POST", _url(micro, "preliminary"), micro["scientist"]).status_code == 403

    sent = _send(client, "POST", _url(micro, "preliminary"), micro["chief"])

    assert sent.status_code == 200, sent.text
    test = sent.json()["tests"][0]
    assert test["status"] == "preliminary" and test["preliminary_by"]
    assert sent.json()["status"] == "in_progress"  # the sample stays on the bench
    assert set(_work(lab)) == {"done"}
    html = captured[0]
    assert "Preliminary report" in html
    assert "Medical Microbiology" in html
    assert "Many Gram-negative bacilli" in html
    assert "Culture in progress" in html
    assert "20-25 /HPF" in html
    assert "Preliminary report sent by" in html
    assert db.execute(text("SELECT kind FROM reports_pdf")).scalar_one() == "preliminary"


def test_the_final_report_locks_the_work(
    client: TestClient,
    db: Connection,
    lab: Any,
    micro: dict[str, Any],
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    work = _ready_with_ecoli(client, micro, people)

    released = _send(client, "POST", _url(micro, "release"), micro["chief"])

    assert released.status_code == 200, released.text
    assert released.json()["status"] == "released"
    assert released.json()["tests"][0]["verified_by"]
    assert set(_work(lab)) == {"done"}
    html = captured[-1]
    assert "Final report" in html
    assert "Escherichia coli" in html and "Heavy growth, &gt;10^5 CFU/mL" in html
    assert 'class="result r">R<' in html  # resistant: the letter, and Eosin
    assert "Nitrofurantoin" in html and "Treat according to sensitivity." in html
    assert "Sensitivity: S sensitive" in html

    locked = _save(client, micro, work, 1)
    assert (locked.status_code, locked.json()["code"]) == (409, "wrong_step")


def test_an_amendment_is_a_new_version_with_its_reason(
    client: TestClient,
    db: Connection,
    lab: Any,
    micro: dict[str, Any],
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    work = _ready_with_ecoli(client, micro, people)
    _send(client, "POST", _url(micro, "release"), micro["chief"])
    _work(lab)
    url = f"/v1/micro/samples/{micro['sample']}/tests/{micro['test']}/amend"
    corrected: dict[str, Any] = {**work, "comment": "Ciprofloxacin re-read on a fresh plate."}
    corrected["isolates"][0]["susceptibilities"][1]["result"] = "S"

    assert (
        _send(
            client,
            "PUT",
            url,
            micro["scientist"],
            {"work": corrected, "expected_version": 1, "reason": "Re-read"},
        ).status_code
        == 403
    )
    no_reason = _send(
        client, "PUT", url, micro["chief"], {"work": corrected, "expected_version": 1}
    )
    assert no_reason.status_code == 422

    amended = _send(
        client,
        "PUT",
        url,
        micro["chief"],
        {"work": corrected, "expected_version": 1, "reason": "Ciprofloxacin zone misread"},
    )

    assert amended.status_code == 200, amended.text
    test = amended.json()["tests"][0]
    assert (test["status"], test["version"]) == ("amended", 2)
    assert test["history"][0]["reason"] == "Ciprofloxacin zone misread"
    assert set(_work(lab)) == {"done"}
    html = captured[-1]
    assert "Amended report" in html
    assert "Reason for amendment: Ciprofloxacin zone misread" in html
    kinds = db.execute(text("SELECT kind FROM reports_pdf ORDER BY version")).scalars().all()
    assert kinds == ["final", "amended"]


def test_a_chief_sends_it_back_with_a_note(
    client: TestClient, micro: dict[str, Any], people: dict[str, dict[str, str]]
) -> None:
    _ready_with_ecoli(client, micro, people)
    back = _send(
        client, "POST", _url(micro, "send-back"), micro["chief"], {"note": "Re-read the plate"}
    )
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "in_progress"


def test_a_late_preliminary_job_makes_nothing_after_the_final(
    client: TestClient,
    db: Connection,
    lab: Any,
    micro: dict[str, Any],
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    """The preliminary job still waiting when the final is released must not put a
    'preliminary' PDF on top of the final one."""
    _save(client, micro, DAY_ONE, 0)
    _send(client, "POST", _url(micro, "preliminary"), micro["chief"])  # job queued, not run
    lists = _lists(client, people)
    isolate = {
        "organism_id": lists["ecoli"],
        "growth": "heavy",
        "susceptibilities": [{"antibiotic_id": lists["ab"]["Gentamicin"], "result": "S"}],
    }
    _save(client, micro, _grew([isolate]), 1)
    _send(client, "POST", _url(micro, "ready"), micro["scientist"])
    _send(client, "POST", _url(micro, "release"), micro["chief"])

    assert set(_work(lab)) == {"done"}
    kinds = db.execute(text("SELECT kind FROM reports_pdf")).scalars().all()
    assert kinds == ["final"]


@pytest.mark.skipif(
    not pdf.engine_available() and not os.environ.get("REQUIRE_PDF_ENGINE"),
    reason="PDF engine needs Linux libraries (runs in CI, where it is required)",
)
def test_a_real_microbiology_pdf_is_made(
    client: TestClient,
    db: Connection,
    lab: Any,
    micro: dict[str, Any],
    people: dict[str, dict[str, str]],
) -> None:
    """The template laid out by the real engine (CI): organism names, S/I/R tables."""
    _ready_with_ecoli(client, micro, people)
    _send(client, "POST", _url(micro, "release"), micro["chief"])
    assert set(_work(lab)) == {"done"}
    key, size = db.execute(text("SELECT storage_key, size_bytes FROM reports_pdf")).one()
    document = (Path(get_settings().storage_dir) / key).read_bytes()
    assert document.startswith(b"%PDF")
    assert size == len(document) > 5_000
