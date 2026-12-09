"""Result reports (decision 041): made by the worker after release and after each
amendment, stored with a fingerprint, opened only by the Manager and the section's
scientists, every opening audited.

The PDF engine needs Linux libraries, so most tests capture the HTML the engine would
receive; `test_a_real_pdf_is_made` runs the engine itself (CI, Docker) and is skipped
on a laptop without it.
"""

import asyncio
import os
import re
import sys
import zlib
from collections.abc import Coroutine
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from fontTools.ttLib import TTFont
from sqlalchemy import Connection, text

from app.core.config import get_settings
from app.modules.catalogue.defaults import TESTS
from app.modules.delivery import pdf
from app.modules.outbox import service as outbox
from app.testing import enable_sections, make_lab, make_user, session_headers
from app.workers.handlers import handle


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    return asyncio.run(coroutine, **options)


def _as(db: Connection, lab: UUID, role: str, email: str, *sections: str) -> dict[str, str]:
    user = make_user(db, lab, email, roles=(role,), sections=sections)
    return session_headers(db, lab, user, (role,), sections)


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, "demo")
    enable_sections(db, lab_id, "chem_path", "haematology")
    return lab_id


@pytest.fixture
def people(db: Connection, lab: UUID) -> dict[str, dict[str, str]]:
    return {
        "manager": _as(db, lab, "manager", "ifeoma@demo-lab.example"),
        "desk": _as(db, lab, "front_desk", "blessing@demo-lab.example"),
        "chem": _as(db, lab, "lab_scientist", "tunde@demo-lab.example", "chem_path"),
        "chief": _as(db, lab, "chief_scientist", "amaka@demo-lab.example", "chem_path"),
        "haem_chief": _as(db, lab, "chief_scientist", "musa@demo-lab.example", "haematology"),
    }


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Stand in for the PDF engine: keep the HTML, return small fake PDF bytes."""
    pages: list[str] = []

    def fake(html: str) -> bytes:
        pages.append(html)
        return b"%PDF-1.7 test " + str(len(pages)).encode()

    monkeypatch.setattr(pdf, "html_to_pdf", fake)
    return pages


def _released(
    client: TestClient,
    people: dict[str, dict[str, str]],
    potassium: str,
    *,
    release: bool = True,
    phone: str | None = None,
) -> str:
    manager, desk = people["manager"], people["desk"]
    client.post("/v1/catalogue/defaults", headers=manager)
    tests = {t["code"]: t for t in client.get("/v1/catalogue/tests", headers=manager).json()}
    eucr = tests["EUCR"]["id"]
    client.patch(f"/v1/catalogue/tests/{eucr}", json={"price_kobo": 1000}, headers=manager)
    patient = client.post(
        "/v1/patients",
        json={
            "surname": "O'Brien",
            "other_names": "Ada",
            "sex": "F",
            "date_of_birth": "1966-03-10",
            "phone": phone,
        },
        headers=desk,
    ).json()["id"]
    made = client.post(
        "/v1/requests",
        json={"patient_id": patient, "test_ids": [eucr], "clinical_details": "Weakness <b>"},
        headers=desk,
    ).json()
    client.post(
        f"/v1/requests/{made['id']}/payment",
        json={"method": "cash", "amount_kobo": made["amount_kobo"]},
        headers=desk,
    )
    sample_id = str(made["containers"][0]["id"])
    client.post(f"/v1/samples/{sample_id}/collect", json={}, headers=desk)
    client.post(f"/v1/samples/{sample_id}/receive", headers=people["chem"])
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=people["chem"]).json()
    test = sheet["tests"][0]
    ids = {p["code"]: p["id"] for p in test["parameters"]}
    values = {"NA": "140", "K": potassium, "CL": "104", "HCO3": "24", "UREA": "5", "CREA": "88"}
    client.put(
        f"/v1/results/sample/{sample_id}",
        json={
            "tests": [
                {
                    "test_id": test["id"],
                    "values": [{"parameter_id": ids[c], "value": v} for c, v in values.items()],
                }
            ]
        },
        headers=people["chem"],
    )
    if release:
        released = client.post(f"/v1/results/sample/{sample_id}/verify", headers=people["chief"])
        assert released.status_code == 200, released.text
    return sample_id


def _work(lab: UUID) -> list[str]:
    """What the worker does: take every due event and handle it."""
    due = _run(outbox.claim_due())
    return [_run(outbox.process(d.id, lab, handle)) for d in due]


def test_release_makes_a_final_report(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    sample_id = _released(client, people, potassium="6.5")
    pending = client.get(f"/v1/reports/sample/{sample_id}", headers=people["chief"]).json()
    assert (pending["items"], pending["pending"]) == ([], True)

    assert set(_work(lab)) == {"done"}  # the report (and any alert events)

    html = captured[0]
    assert "Final report" in html
    assert "Chemical Pathology" in html
    assert "O&#39;BRIEN, Ada" in html  # escaped, never raw markup
    assert "Weakness &lt;b&gt;" in html
    assert "μmol/L" in html and "µmol/L" not in html  # the mu our fonts have
    assert ">CH<" in html  # potassium 6.5: the flag letters, not colour alone
    assert "calculated" in html  # eGFR and anion gap
    row = db.execute(text("SELECT version, kind, size_bytes, sha256 FROM reports_pdf")).one()
    assert (row.version, row.kind) == (1, "final")
    stored = Path(get_settings().storage_dir).rglob("*.pdf")
    assert any(p.read_bytes().startswith(b"%PDF") for p in stored)
    audit = db.execute(text("SELECT after FROM audit_log WHERE action = 'report.generated'")).one()
    assert audit.after["sha256"] == row.sha256

    listed = client.get(f"/v1/reports/sample/{sample_id}", headers=people["chief"]).json()
    assert (listed["pending"], [i["version"] for i in listed["items"]]) == (False, [1])


def test_an_amendment_adds_an_amended_report_and_keeps_the_first(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    sample_id = _released(client, people, potassium="6.5")
    _work(lab)
    sheet = client.get(f"/v1/results/sample/{sample_id}", headers=people["chief"]).json()
    k = next(p for p in sheet["tests"][0]["parameters"] if p["code"] == "K")
    amended = client.post(
        f"/v1/results/sample/{sample_id}/amend",
        json={
            "reason": "Haemolysed; re-run on a fresh sample",
            "tests": [
                {
                    "test_id": sheet["tests"][0]["id"],
                    "values": [{"parameter_id": k["id"], "value": "4.3"}],
                }
            ],
        },
        headers=people["chief"],
    )
    assert amended.status_code == 200, amended.text

    assert set(_work(lab)) == {"done"}  # the report (and any alert events)

    html = captured[1]
    assert "Amended report" in html
    assert "Amended, was 6.5" in html
    assert "Reason for amendment: Haemolysed; re-run on a fresh sample" in html
    assert "Amended by" in html
    kinds = db.execute(text("SELECT version, kind FROM reports_pdf ORDER BY version")).all()
    assert [(r.version, r.kind) for r in kinds] == [(1, "final"), (2, "amended")]
    listed = client.get(f"/v1/reports/sample/{sample_id}", headers=people["manager"]).json()
    assert [i["kind"] for i in listed["items"]] == ["amended", "final"]  # newest first


def test_a_repeated_job_makes_no_second_report(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    _released(client, people, potassium="4.2")
    event = _run(outbox.claim_due())[0]
    db.execute(text("UPDATE outbox SET processed_at = NULL"))
    assert _run(outbox.process(event.id, lab, handle)) == "done"
    # The worker died after the commit but before acknowledging; the job runs again.
    db.execute(text("UPDATE outbox SET processed_at = NULL"))
    assert _run(outbox.process(event.id, lab, handle)) == "done"
    assert db.execute(text("SELECT count(*) FROM reports_pdf")).scalar() == 1


def test_only_the_manager_and_the_sections_scientists_open_reports(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    sample_id = _released(client, people, potassium="4.2")
    _work(lab)
    report_id = client.get(f"/v1/reports/sample/{sample_id}", headers=people["chem"]).json()[
        "items"
    ][0]["id"]

    for who in ("manager", "chief", "chem", "desk"):  # Front Desk prints (decision 042)
        opened = client.get(f"/v1/reports/{report_id}/pdf", headers=people[who])
        assert opened.status_code == 200, (who, opened.text)
        assert opened.headers["content-type"] == "application/pdf"
        assert opened.headers["cache-control"] == "no-store"
        assert opened.headers["content-disposition"].startswith('inline; filename="report-')
        assert opened.content.startswith(b"%PDF")
    # Another section's Chief Scientist sees nothing of it.
    assert (
        client.get(f"/v1/reports/{report_id}/pdf", headers=people["haem_chief"]).status_code == 403
    )
    listed = client.get(f"/v1/reports/sample/{sample_id}", headers=people["haem_chief"])
    assert listed.status_code == 403

    audited = db.execute(text("SELECT count(*) FROM audit_log WHERE action = 'report.opened'"))
    assert audited.scalar() == 4


def test_front_desk_never_sees_results_before_release(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    sample_id = _released(client, people, potassium="4.2", release=False)  # awaiting verify
    listed = client.get(f"/v1/reports/sample/{sample_id}", headers=people["desk"])
    assert listed.status_code == 403


def test_a_file_changed_in_storage_is_refused(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    captured: list[str],
) -> None:
    sample_id = _released(client, people, potassium="4.2")
    _work(lab)
    key = db.execute(text("SELECT storage_key FROM reports_pdf")).scalar_one()
    (Path(get_settings().storage_dir) / key).write_bytes(b"%PDF-1.7 tampered")
    report_id = client.get(f"/v1/reports/sample/{sample_id}", headers=people["chief"]).json()[
        "items"
    ][0]["id"]

    refused = client.get(f"/v1/reports/{report_id}/pdf", headers=people["chief"])

    assert (refused.status_code, refused.json()["code"]) == (500, "report_integrity")


def test_a_failed_report_shows_as_failed(
    client: TestClient,
    db: Connection,
    lab: UUID,
    people: dict[str, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(html: str) -> bytes:
        raise pdf.PdfEngineMissing("PDF engine not available on this computer")

    monkeypatch.setattr(pdf, "html_to_pdf", missing)
    sample_id = _released(client, people, potassium="4.2")
    for _ in range(4):
        db.execute(text("UPDATE outbox SET available_at = now() - interval '1 second'"))
        _work(lab)

    row = db.execute(text("SELECT failed_at, last_error FROM outbox")).one()
    assert row.failed_at is not None
    assert row.last_error == "EventError: PDF engine not available on this computer"
    listed = client.get(f"/v1/reports/sample/{sample_id}", headers=people["chief"]).json()
    assert (listed["pending"], listed["failed"]) == (False, True)


def test_our_fonts_print_every_character_of_the_default_catalogue() -> None:
    # A character missing from the fonts prints as an empty box in a result unit.
    covered: set[int] = set()
    for name in ("AtkinsonHyperlegibleNext.ttf", "AtkinsonHyperlegibleMono.ttf"):
        font = TTFont(pdf.FONTS / name)
        covered |= set(font.getBestCmap())
    words = [
        text
        for test in TESTS
        for text in [
            test.name,
            *[p.name for p in test.parameters],
            *[p.unit or "" for p in test.parameters],
        ]
    ]
    missing = {
        ch
        for word in words
        for ch in pdf.printable(word)
        if ord(ch) not in covered and ch not in pdf.SUPERSCRIPTS  # set as <sup> digits
    }
    assert missing == set()


@pytest.mark.skipif(
    not pdf.engine_available() and not os.environ.get("REQUIRE_PDF_ENGINE"),
    reason="PDF engine needs Linux libraries (runs in CI, where it is required)",
)
def test_a_real_pdf_is_made(
    client: TestClient, db: Connection, lab: UUID, people: dict[str, dict[str, str]]
) -> None:
    _released(client, people, potassium="6.5")
    assert set(_work(lab)) == {"done"}  # the report (and any alert events)
    key, size = db.execute(text("SELECT storage_key, size_bytes FROM reports_pdf")).one()
    document = (Path(get_settings().storage_dir) / key).read_bytes()
    assert document.startswith(b"%PDF")
    assert size == len(document) > 5_000
    # Our own fonts are embedded, not the fallback (the body once printed in DejaVu
    # because of a font-name clash). PDF objects are compressed, so unpack them first.
    unpacked = document + b"".join(
        _inflate(chunk) for chunk in re.findall(rb"stream\r?\n(.*?)endstream", document, re.S)
    )
    fonts = set(re.findall(rb"/(?:FontName|BaseFont) */[A-Z]{6}\+([A-Za-z-]+)", unpacked))
    assert {b"Atkinson-Hyperlegible-Next", b"Atkinson-Hyperlegible-Mono"} <= fonts
    assert b"Instrument-Serif" in fonts
    assert not any(name.startswith(b"DejaVu") for name in fonts)


def _inflate(chunk: bytes) -> bytes:
    try:
        return zlib.decompress(chunk)
    except zlib.error:
        return b""


def test_superscript_units_print_as_real_superscripts() -> None:
    times = chr(0x00D7)  # the multiplication sign, as units spell it
    assert str(pdf.unit_html(f"{times}10⁹/L")) == f"{times}10<sup>9</sup>/L"
    assert str(pdf.unit_html(f"{times}10¹²/L")) == f"{times}10<sup>12</sup>/L"
    assert str(pdf.unit_html("<b>")) == "&lt;b&gt;"  # still escaped
