"""No endpoint serves another lab's records (TESTING.md §11: access control / IDOR).

Lab A has real records made through the API: catalogue, a patient, a paid request, a
released sample, microbiology lists; plus a report, a statement and a critical alert.
Lab B has one person holding every role in every section. Every endpoint that takes an
id, listed from the API's own OpenAPI document, is called as Lab B with Lab A's ids:
- a read must answer 403 or 404 (never Lab A's data);
- a write must never succeed (403, 404, 409 or 422), and never crash (500);
- afterwards Lab A's records are exactly as they were, and Lab B wrote nothing there.

A new endpoint with an id this test doesn't know fails it, so nobody can add one
without proving it's isolated. Public lab pages by slug are open by design.
"""

import re
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.ids import uuid7
from app.main import app
from app.modules.delivery.tests.test_reports import (  # shared set-up
    _released,
    captured,  # noqa: F401  (fixture: no real PDF engine)
    lab,  # noqa: F401  (fixture: Lab A)
    people,  # noqa: F401  (fixture: Lab A's staff)
)
from app.testing import enable_sections, make_lab, make_user, session_headers

PUBLIC = {"slug"}  # the lab's public pages: open to anyone by design (decision 055)
ALL_ROLES = ("manager", "chief_scientist", "lab_scientist", "front_desk")
ALL_SECTIONS = ("chem_path", "haematology", "microbiology")

# Plausible bodies for writes, so they reach the lookup instead of stopping at
# validation. Writes without an entry are sent `{}` (or nothing).
BODIES: dict[str, Any] = {
    "PATCH /v1/patients/{patient_id}": {"surname": "Changed"},
    "POST /v1/requests/{request_id}/payment": {"method": "cash", "amount_kobo": 1000},
    "POST /v1/requests/{request_id}/pay-later": {"reason": "Testing isolation"},
    "PATCH /v1/catalogue/tests/{test_id}": {"price_kobo": 1},
    "PATCH /v1/staff/{user_id}": {"full_name": "Changed Name"},
    "POST /v1/results/sample/{sample_id}/send-back": {"comment": "Testing isolation"},
    "POST /v1/samples/{sample_id}/reject": {"reason": "haemolysed"},
}


def _snapshot(db: Connection, lab_id: UUID) -> dict[str, Any]:
    """Everything an attacker might try to change in Lab A."""

    def one(sql: str) -> list[Any]:
        return list(db.execute(text(sql), {"lab": lab_id}).all())

    return {
        "patients": one("SELECT id, surname, other_names FROM patients WHERE lab_id = :lab"),
        "requests": one("SELECT id, payment_status FROM requests WHERE lab_id = :lab"),
        "samples": one("SELECT id, status FROM samples WHERE lab_id = :lab ORDER BY id"),
        "runs": one("SELECT id, status FROM test_runs WHERE lab_id = :lab ORDER BY id"),
        "results": one("SELECT count(*) FROM results WHERE lab_id = :lab"),
        "tests": one("SELECT id, price_kobo FROM tests WHERE lab_id = :lab ORDER BY id"),
        "users": one("SELECT id, full_name, status FROM users WHERE lab_id = :lab ORDER BY id"),
        "alerts": one("SELECT id, status FROM critical_alerts WHERE lab_id = :lab"),
        "links": one("SELECT count(*) FROM result_links WHERE lab_id = :lab"),
    }


def _lab_a_ids(db: Connection, lab_id: UUID, sample_id: str) -> dict[str, str]:
    def first(sql: str) -> str:
        return str(db.execute(text(sql), {"lab": lab_id}).scalar_one())

    sample = db.execute(
        text("SELECT barcode, request_id FROM samples WHERE id = :id"), {"id": sample_id}
    ).one()
    patient = first("SELECT patient_id FROM requests WHERE lab_id = :lab LIMIT 1")
    test = first("SELECT id FROM tests WHERE lab_id = :lab AND code = 'EUCR'")
    user = first("SELECT id FROM users WHERE lab_id = :lab ORDER BY created_at LIMIT 1")

    report, statement, alert = uuid7(), uuid7(), uuid7()
    result = first("SELECT id FROM results WHERE lab_id = :lab LIMIT 1")
    db.execute(
        text(
            "INSERT INTO reports_pdf (id, lab_id, sample_id, version, kind, storage_key, "
            "sha256, size_bytes, source_event_id) VALUES (:id, :lab, :sample, 1, 'final', "
            ":key, :sha, 10, :event)"
        ),
        {
            "id": report,
            "lab": lab_id,
            "sample": sample_id,
            "key": f"labs/{lab_id}/reports/{report}.pdf",
            "sha": "0" * 64,
            "event": uuid7(),
        },
    )
    db.execute(
        text(
            "INSERT INTO statements (id, lab_id, kind, period_from, period_to, sections, "
            "requested_by) VALUES (:id, :lab, 'summary', current_date - 7, current_date, "
            "ARRAY['chem_path']::lab_section[], :user)"
        ),
        {"id": statement, "lab": lab_id, "user": user},
    )
    db.execute(
        text(
            "INSERT INTO critical_alerts (id, lab_id, sample_id, result_id, section, "
            "parameter_code, level) VALUES (:id, :lab, :sample, :result, 'chem_path', 'K', 3)"
        ),
        {"id": alert, "lab": lab_id, "sample": sample_id, "result": result},
    )
    db.commit()
    return {
        "user_id": user,
        "test_id": test,
        "specimen_id": first("SELECT id FROM specimen_types WHERE lab_id = :lab LIMIT 1"),
        "parameter_id": first("SELECT id FROM parameters WHERE lab_id = :lab LIMIT 1"),
        "patient_id": patient,
        "request_id": str(sample.request_id),
        "barcode": sample.barcode,
        "sample_id": sample_id,
        "organism_id": first("SELECT id FROM organisms WHERE lab_id = :lab LIMIT 1"),
        "antibiotic_id": first("SELECT id FROM antibiotics WHERE lab_id = :lab LIMIT 1"),
        "panel_id": first("SELECT id FROM antibiotic_panels WHERE lab_id = :lab LIMIT 1"),
        "statement_id": str(statement),
        "report_id": str(report),
        "alert_id": str(alert),
    }


def test_no_endpoint_serves_another_labs_records(
    client: TestClient,
    db: Connection,
    lab: UUID,  # noqa: F811
    people: dict[str, dict[str, str]],  # noqa: F811
    captured: list[str],  # noqa: F811
) -> None:
    # ── Lab A: real records ──────────────────────────────────────────────
    sample_id = _released(client, people, "4.1")
    assert client.post("/v1/micro/lists/defaults", headers=people["manager"]).status_code < 300
    ids = _lab_a_ids(db, lab, sample_id)

    # ── Every endpoint that takes an id, from the API's own list ───────────
    unknown: set[str] = set()
    targets: list[tuple[str, str, str]] = []  # (verb, path, url)
    for path, operations in app.openapi()["paths"].items():
        if path.startswith("/v1/platform") or path.startswith("/v1/public"):
            continue  # the console has its own tests; public links work by token
        names = re.findall(r"{(\w+)}", path)
        if not names or set(names) <= PUBLIC:
            continue
        missing = [n for n in names if n not in ids]
        if missing:
            unknown.update(missing)
            continue
        targets += [(verb.upper(), path, path.format(**ids)) for verb in operations]
    assert not unknown, f"Endpoints with ids this test doesn't cover yet: {sorted(unknown)}"
    assert len(targets) >= 40, f"Only {len(targets)} calls: the endpoint list looks wrong"

    # ── Control: someone inside Lab A finds every record ───────────────────
    # Their reads must not be 404, which proves the ids are real and Lab B's refusals
    # below mean something. Done first: some reads are audited.
    insider = make_user(db, lab, "insider@demo-lab.example", roles=ALL_ROLES, sections=ALL_SECTIONS)
    inside = session_headers(db, lab, insider, ALL_ROLES, ALL_SECTIONS)
    db.commit()
    not_found_inside = [
        f"GET {path}"
        for verb, path, url in targets
        if verb == "GET" and client.get(url, headers=inside).status_code == 404
    ]
    assert not not_found_inside, f"Lab A's own staff got 404 (bad test ids): {not_found_inside}"

    before = _snapshot(db, lab)
    audit_before = db.execute(
        text("SELECT count(*) FROM audit_log WHERE lab_id = :lab"), {"lab": lab}
    ).scalar_one()

    # ── Lab B: one person who can do everything there ──────────────────────
    other = make_lab(db, "other-lab")
    enable_sections(db, other, *ALL_SECTIONS)
    intruder = make_user(
        db, other, "intruder@other-lab.example", roles=ALL_ROLES, sections=ALL_SECTIONS
    )
    headers = session_headers(db, other, intruder, ALL_ROLES, ALL_SECTIONS)
    db.commit()

    leaks: list[str] = []
    for verb, path, url in targets:
        send = {**headers, "Idempotency-Key": str(uuid4()), "X-CSRF-Protection": "1"}
        if verb == "GET":
            response = client.get(url, headers=send)
            allowed = {403, 404}
        else:
            body = BODIES.get(f"{verb} {path}", {})
            response = client.request(verb, url, json=body, headers=send)
            allowed = {403, 404, 409, 422}
        if response.status_code not in allowed:
            leaks.append(f"{verb} {path} -> {response.status_code}: {response.text[:120]}")
    assert not leaks, "Lab B reached Lab A's records:\n" + "\n".join(leaks)

    # ── Lab A untouched ───────────────────────────────────────────────────
    assert _snapshot(db, lab) == before
    audit_after = db.execute(
        text("SELECT count(*) FROM audit_log WHERE lab_id = :lab"), {"lab": lab}
    ).scalar_one()
    assert audit_after == audit_before


def test_another_section_cannot_act_on_a_sample(
    client: TestClient,
    db: Connection,
    lab: UUID,  # noqa: F811
    people: dict[str, dict[str, str]],  # noqa: F811
    captured: list[str],  # noqa: F811
) -> None:
    """Haematology staff can't enter, verify, send back or amend a Chemical Pathology
    sample: only that section's Chief Scientists verify (CLAUDE.md, ROLES.md)."""
    sample = _released(client, people, "4.2", release=False)  # entered, awaiting a Chief
    haem_scientist = make_user(
        db, lab, "ngozi@demo-lab.example", roles=("lab_scientist",), sections=("haematology",)
    )
    haem = {
        "scientist": session_headers(db, lab, haem_scientist, ("lab_scientist",), ("haematology",)),
        "chief": people["haem_chief"],
    }
    db.commit()
    # Real values, from the sheet the sample's own section sees, so only the section
    # rule can stop these (not validation of an empty body).
    sheet = client.get(f"/v1/results/sample/{sample}", headers=people["chem"]).json()
    values = [
        {
            "test_id": test["id"],
            "values": [{"parameter_id": p["id"], "value": "5.0"} for p in test["parameters"]],
        }
        for test in sheet["tests"]
    ]

    def refused(attempts: list[tuple[str, str, dict[str, Any] | None]]) -> list[str]:
        reached = []
        for who, headers in haem.items():
            for verb, url, body in attempts:
                send = {**headers, "Idempotency-Key": str(uuid4())}
                response = client.request(verb, url, json=body, headers=send)
                if response.status_code < 400 or response.status_code >= 500:
                    reached.append(f"{who}: {verb} {url} -> {response.status_code}")
        return reached

    # While it waits for verification.
    before = _snapshot(db, lab)
    reached = refused(
        [
            ("PUT", f"/v1/results/sample/{sample}", {"tests": values}),
            ("POST", f"/v1/results/sample/{sample}/verify", None),
            ("POST", f"/v1/results/sample/{sample}/send-back", {"comment": "Not my section"}),
            ("POST", f"/v1/samples/{sample}/reject", {"reason": "haemolysed"}),
        ]
    )
    assert not reached, "Another section acted on a sample:\n" + "\n".join(reached)
    assert _snapshot(db, lab) == before

    # Once its own Chief has released it: no amendment from another section either.
    verified = client.post(f"/v1/results/sample/{sample}/verify", headers=people["chief"])
    assert verified.status_code == 200, verified.text
    before = _snapshot(db, lab)
    reached = refused(
        [("POST", f"/v1/results/sample/{sample}/amend", {"tests": values, "reason": "Not mine"})]
    )
    assert not reached, "Another section amended a sample:\n" + "\n".join(reached)
    assert _snapshot(db, lab) == before
