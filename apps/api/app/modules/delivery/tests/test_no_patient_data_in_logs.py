"""No patient data in logs (CLAUDE.md; TESTING.md §11: "Logs and Sentry contain no
patient names, phone numbers or results"; decision 073).

A whole patient journey runs through the API and the worker with distinctive,
fictional details: registration, a request with clinical notes, a critical result,
verification and release, the background jobs (report PDF, critical alert), patient
search by name and by phone, the patient's result link, and a rejected form that
carries patient data. Every log record written along the way, at every level and with
any exception text, must be free of those details. Sentry has its own test
(health/tests/test_observability.py).
"""

import asyncio
import logging
import sys
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    _work,
    captured,  # noqa: F401  (fixture: no real PDF engine)
    lab,  # noqa: F401  (fixture: the lab)
    people,  # noqa: F401  (fixture: its staff)
)
from app.modules.patients import service as patients_service

PHONE = "2348031234987"  # fictional
# What must never appear: the patient's names, phone (whole or local form), the
# clinical notes, and the result values entered (potassium is critical at 7.93).
SECRETS = ("O'Brien", "OBrien", PHONE, "08031234987", "8031234987", "Weakness", "7.93")


def _all_log_text(records: list[logging.LogRecord]) -> str:
    """Each record as a handler would write it, exception and stack included."""
    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    return "\n".join(formatter.format(record) + " " + repr(record.args) for record in records)


def test_logs_hold_no_patient_data(
    client: TestClient,
    lab: UUID,  # noqa: F811
    people: dict[str, dict[str, str]],  # noqa: F811
    captured: list[str],  # noqa: F811
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.DEBUG)  # everything, from every logger

    sample = _released(client, people, "7.93", phone=PHONE)
    _work(lab)  # the worker: report PDF, critical alert and its escalation

    desk = people["desk"]
    for query in ("O'Brien", PHONE):
        found = client.post("/v1/patients/search", json={"query": query}, headers=desk)
        assert found.status_code == 200
    link = client.post(
        f"/v1/reports/sample/{sample}/patient-link",
        headers={**desk, "Idempotency-Key": str(uuid4())},
    )
    assert link.status_code == 200, link.text

    # A form the API refuses, full of patient data: the refusal mustn't log the body.
    refused: dict[str, Any] = {
        "surname": "O'Brien",
        "other_names": "Ada",
        "sex": "unknown",
        "date_of_birth": "not a date",
        "phone": PHONE,
    }
    assert client.post("/v1/patients", json=refused, headers=desk).status_code == 422

    # An unexpected database error that quotes the patient, as Postgres does: the API
    # logs the full error for support, so this is where data would slip into logs.
    def database_error(*_: Any, **__: Any) -> None:
        raise RuntimeError(
            'new row for relation "patients" violates check constraint "patients_dob"\n'
            f"DETAIL:  Failing row contains (0193, O'Brien, Ada, F, 1966-03-10, {PHONE}).\n"
            "duplicate key value violates unique constraint\n"
            f"DETAIL:  Key (lab_id, phone)=(0193, {PHONE}) already exists."
        )

    monkeypatch.setattr(patients_service, "search", database_error)
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    with TestClient(app, raise_server_exceptions=False, backend_options=options) as raw:
        crashed = raw.post("/v1/patients/search", json={"query": "O'Brien"}, headers=desk)
    assert crashed.status_code == 500
    assert "O'Brien" not in crashed.text and PHONE not in crashed.text

    text = _all_log_text(caplog.records)
    assert "Unhandled error" in text, "the error wasn't logged: the capture isn't working"
    assert "RuntimeError" in text and "violates check constraint" in text  # still useful
    leaked = [secret for secret in SECRETS if secret in text]
    assert not leaked, f"Patient data in the logs: {leaked}"
