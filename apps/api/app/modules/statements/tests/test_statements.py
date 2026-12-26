"""Lab statements (decision 060): the Manager's code to make one, made by the worker,
read on screen (audited), downloaded only with the code again and a written reason."""

import os
import time
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.config import get_settings
from app.core.platform_security import TOTP_PERIOD, encrypt_secret
from app.modules.delivery import pdf
from app.modules.delivery.tests.test_reports import _released, _work, captured, lab, people

__all__ = ["captured", "lab", "people"]  # fixtures used by name below

SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"  # test-only


@pytest.fixture
def codes(db: Connection, people: dict[str, dict[str, str]]) -> Iterator[str]:
    """The Manager's authenticator, and its next unused code each time one is taken. A
    code works once and the server accepts one step either side of now, so each code is
    worked out when it's used: the oldest step still allowed, after the last one used.
    (Worked out up front, a test crossing a 30-second boundary got a stale code.)"""
    db.execute(
        text("UPDATE users SET totp_secret_enc = :s WHERE email = 'ifeoma@demo-lab.example'"),
        {"s": encrypt_secret(SECRET)},
    )
    totp = pyotp.TOTP(SECRET, interval=TOTP_PERIOD)

    def generate() -> Iterator[str]:
        last: int | None = None
        while True:
            clock = time.time()
            now = int(clock // TOTP_PERIOD)
            # The oldest allowed step, unless it's about to expire: a code taken in the
            # last seconds of a step would be two steps old by the time it's checked.
            oldest = now - 1 if clock - now * TOTP_PERIOD < TOTP_PERIOD - 5 else now
            step = oldest if last is None else max(oldest, last + 1)
            while step > int(time.time() // TOTP_PERIOD) + 1:
                time.sleep(0.5)  # too far ahead: wait until the clock allows it
            last = step
            yield totp.at(step * TOTP_PERIOD)

    return generate()


def _post(client: TestClient, url: str, who: dict[str, str], body: Any) -> Any:
    return client.post(url, json=body, headers={**who, "Idempotency-Key": str(uuid4())})


def _ask(client: TestClient, who: dict[str, str], code: str, kind: str = "summary") -> Any:
    today = date.today()
    return _post(
        client,
        "/v1/statements",
        who,
        {
            "period_from": (today - timedelta(days=1)).isoformat(),
            "period_to": (today + timedelta(days=1)).isoformat(),
            "sections": ["chem_path"],
            "kind": kind,
            "code": code,
        },
    )


def test_the_code_makes_one_and_the_worker_fills_it(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    codes: Iterator[str],
    captured: list[str],
) -> None:
    _released(client, people, potassium="6.5")  # received, released, and a critical
    _work(lab)  # its report
    manager = people["manager"]

    wrong = _ask(client, manager, "000000")
    assert wrong.status_code in (400, 401, 422) and wrong.json()["code"] == "code_invalid"
    asked = _ask(client, manager, next(codes), kind="detailed")
    assert asked.status_code == 200, asked.text
    statement = asked.json()
    assert statement["status"] == "pending"
    reused = _ask(client, manager, "000000")  # nothing duplicated by a repeat
    assert reused.status_code != 200

    assert set(_work(lab)) == {"done"}
    seen = client.get(f"/v1/statements/{statement['id']}", headers=manager).json()
    assert seen["status"] == "ready"
    totals = seen["data"]["totals"]
    assert (totals["received"], totals["released"], totals["criticals"]) == (1, 1, 1)
    assert seen["data"]["sections"][0]["tests"] == [{"code": "EUCR", "count": 1}]
    line = seen["data"]["lines"][0]
    assert line["patient"] == "O'BRIEN, Ada" and "K" in line["criticals"]
    assert seen["viewer"]  # the watermark names who is looking
    assert "Made for" in captured[-1] and "O&#39;BRIEN, Ada" in captured[-1]
    viewed = db.execute(text("SELECT count(*) FROM audit_log WHERE action = 'statement.viewed'"))
    assert viewed.scalar() == 1


def test_a_summary_has_no_patients(
    client: TestClient,
    lab: UUID,
    people: dict[str, dict[str, str]],
    codes: Iterator[str],
    captured: list[str],
) -> None:
    _released(client, people, potassium="4.2")
    statement = _ask(client, people["manager"], next(codes)).json()
    _work(lab)
    data = client.get(f"/v1/statements/{statement['id']}", headers=people["manager"]).json()["data"]
    assert "lines" not in data
    assert "BRIEN" not in str(data)


def test_a_download_needs_the_code_again_and_a_reason(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    codes: Iterator[str],
    captured: list[str],
) -> None:
    manager = people["manager"]
    statement = _ask(client, manager, next(codes)).json()
    _work(lab)
    url = f"/v1/statements/{statement['id']}/download"

    assert _post(client, url, manager, {"code": next(codes), "reason": "short"}).status_code == 422
    done = _post(client, url, manager, {"code": next(codes), "reason": "Requested by the auditor"})

    assert done.status_code == 200, done.text
    assert done.headers["content-type"] == "application/pdf"
    assert done.headers["cache-control"] == "no-store"
    assert "attachment;" in done.headers["content-disposition"]
    assert done.content.startswith(b"%PDF")
    reason = db.execute(
        text("SELECT after FROM audit_log WHERE action = 'statement.downloaded'")
    ).scalar_one()
    assert reason == {"reason": "Requested by the auditor"}


def test_only_the_manager(
    client: TestClient, people: dict[str, dict[str, str]], codes: Iterator[str]
) -> None:
    for who in ("chief", "chem", "desk"):
        assert _ask(client, people[who], "123456").status_code == 403
        assert client.get("/v1/statements", headers=people[who]).status_code == 403


def test_the_period_is_checked(
    client: TestClient, people: dict[str, dict[str, str]], codes: Iterator[str]
) -> None:
    body: Callable[[str, str], dict[str, Any]] = lambda a, b: {  # noqa: E731
        "period_from": a,
        "period_to": b,
        "sections": ["chem_path"],
        "kind": "summary",
        "code": "123456",
    }
    manager = people["manager"]
    assert (
        _post(client, "/v1/statements", manager, body("2026-12-10", "2026-12-01")).status_code
        == 422
    )
    assert (
        _post(client, "/v1/statements", manager, body("2025-01-01", "2026-12-01")).status_code
        == 422
    )


@pytest.mark.skipif(
    not pdf.engine_available() and not os.environ.get("REQUIRE_PDF_ENGINE"),
    reason="PDF engine needs Linux libraries (runs in CI, where it is required)",
)
def test_a_real_statement_pdf_is_made(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    codes: Iterator[str],
) -> None:
    _released(client, people, potassium="6.5")
    _work(lab)
    statement = _ask(client, people["manager"], next(codes), kind="detailed").json()
    _work(lab)
    key = db.execute(
        text("SELECT pdf_key FROM statements WHERE id = :id"), {"id": statement["id"]}
    ).scalar_one()
    document = (Path(get_settings().storage_dir) / key).read_bytes()
    assert document.startswith(b"%PDF") and len(document) > 5_000
