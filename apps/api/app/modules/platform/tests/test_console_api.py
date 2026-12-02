"""Platform console: 2FA sign-in, lab management, isolation from lab data (decision 015)."""

from typing import Any
from urllib.parse import unquote

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.testing import ADMIN_EMAIL, PASSWORD, make_admin, make_lab, make_user

SECRET = pyotp.random_base32()
NEW_LAB: dict[str, Any] = {
    "name": "Tavnit Labs",
    "slug": "tavnit",
    "address": "12 Example Road, Lagos",
    "timezone": "Africa/Lagos",
    "sections": ["chem_path", "haematology"],
    "manager": {"full_name": "Ifeoma Adeyemi", "email": "Ifeoma@Tavnit-Labs.example"},
}


def _sign_in(client: TestClient, password: str = PASSWORD) -> dict[str, Any]:
    response = client.post(
        "/v1/platform/auth/sign-in", json={"email": ADMIN_EMAIL, "password": password}
    )
    return {"status": response.status_code, **response.json()}


def _token(client: TestClient, db: Connection) -> dict[str, str]:
    make_admin(db, totp_secret=SECRET)
    challenge = _sign_in(client)["challenge"]
    response = client.post(
        "/v1/platform/auth/verify", json={"challenge": challenge, "code": pyotp.TOTP(SECRET).now()}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _actions(db: Connection) -> list[str]:
    return list(db.execute(text("SELECT action FROM audit_log ORDER BY at, id")).scalars())


# ── Sign-in with 2FA ──────────────────────────────────────────────────────
def test_first_sign_in_sets_up_2fa_then_opens_the_console(
    client: TestClient, db: Connection
) -> None:
    make_admin(db)  # no 2FA yet
    step = _sign_in(client)
    assert step["step"] == "setup"
    assert step["setup"]["otpauth_uri"].startswith("otpauth://totp/")
    qr = step["setup"]["qr_image"]
    assert qr.startswith("data:image/svg+xml")
    assert "xmlns" in unquote(qr)  # without the namespace, browsers show nothing

    code = pyotp.TOTP(step["setup"]["secret"]).now()
    response = client.post(
        "/v1/platform/auth/verify", json={"challenge": step["challenge"], "code": code}
    )
    assert response.status_code == 200
    assert response.json()["admin"]["email"] == ADMIN_EMAIL
    assert "refresh-console" in response.headers["set-cookie"]

    stored = db.execute(text("SELECT totp_secret_enc FROM platform_admins")).scalar()
    assert stored and step["setup"]["secret"] not in stored  # encrypted at rest
    assert "platform.2fa_enabled" in _actions(db)
    # Next time it asks for the code, not setup.
    assert _sign_in(client)["step"] == "verify"


def test_wrong_password_is_refused_and_audited_without_a_lab(
    client: TestClient, db: Connection
) -> None:
    make_admin(db, totp_secret=SECRET)
    assert _sign_in(client, password="wrong")["code"] == "invalid_credentials"
    row = db.execute(text("SELECT action, lab_id FROM audit_log")).one()
    assert row.action == "platform.sign_in_failed"
    assert row.lab_id is None


def test_a_code_cannot_be_used_twice(client: TestClient, db: Connection) -> None:
    make_admin(db, totp_secret=SECRET)
    code = pyotp.TOTP(SECRET).now()
    first = client.post(
        "/v1/platform/auth/verify", json={"challenge": _sign_in(client)["challenge"], "code": code}
    )
    replay = client.post(
        "/v1/platform/auth/verify", json={"challenge": _sign_in(client)["challenge"], "code": code}
    )
    assert first.status_code == 200
    assert replay.json()["code"] == "code_invalid"


def test_five_wrong_codes_lock_2fa_for_15_minutes(client: TestClient, db: Connection) -> None:
    make_admin(db, totp_secret=SECRET)
    challenge = _sign_in(client)["challenge"]
    codes = [
        client.post(
            "/v1/platform/auth/verify", json={"challenge": challenge, "code": "000000"}
        ).json()["code"]
        for _ in range(5)
    ]
    assert codes == ["code_invalid"] * 4 + ["too_many_attempts"]
    right = client.post(
        "/v1/platform/auth/verify",
        json={"challenge": challenge, "code": pyotp.TOTP(SECRET).now()},
    )
    assert right.status_code == 429  # even the right code waits out the lock


def test_lab_and_console_tokens_never_cross(client: TestClient, db: Connection) -> None:
    lab = make_lab(db, "demo")
    make_user(db, lab)
    lab_token = client.post(
        "/v1/auth/sign-in",
        json={"lab": "demo", "email": "ada@demo-lab.example", "password": PASSWORD},
    ).json()["access_token"]
    console = _token(client, db)

    assert (
        client.get(
            "/v1/platform/labs", headers={"Authorization": f"Bearer {lab_token}"}
        ).status_code
        == 401
    )
    assert client.get("/v1/auth/me", headers=console).status_code == 401


# ── Labs ──────────────────────────────────────────────────────────────────
def test_create_lab_with_its_first_manager_and_invite(client: TestClient, db: Connection) -> None:
    headers = _token(client, db)

    response = client.post("/v1/platform/labs", json=NEW_LAB, headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["lab"]["slug"] == "tavnit"
    assert body["lab"]["sections"] == ["chem_path", "haematology"]
    assert body["lab"]["staff_count"] == 1
    assert body["invite_url"].startswith("http://localhost:3000/l/tavnit/set-password#token=")

    manager = db.execute(text("SELECT email, status, password_hash FROM users")).one()
    assert manager.email == "ifeoma@tavnit-labs.example"
    assert manager.status == "invited" and manager.password_hash is None
    token = body["invite_url"].split("#token=")[1]
    stored = db.execute(text("SELECT token_hash FROM auth_tokens")).scalar()
    assert stored and token not in stored  # stored hashed
    assert "platform.lab_created" in _actions(db)


def test_create_lab_is_idempotent(client: TestClient, db: Connection) -> None:
    headers = _token(client, db) | {"Idempotency-Key": "create-tavnit-0001"}
    first = client.post("/v1/platform/labs", json=NEW_LAB, headers=headers)
    retry = client.post("/v1/platform/labs", json=NEW_LAB, headers=headers)
    other = client.post("/v1/platform/labs", json=NEW_LAB | {"name": "Other"}, headers=headers)

    assert retry.json()["lab"]["id"] == first.json()["lab"]["id"]
    assert retry.json()["invite_url"] is None  # the one-time link isn't stored
    assert other.json()["code"] == "idempotency_key_reused"
    assert db.execute(text("SELECT count(*) FROM labs")).scalar() == 1


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"slug": "console"}, "slug_reserved"),
        ({"slug": "Bad Slug!"}, "invalid_slug"),
        ({"timezone": "Mars/Olympus"}, "invalid_timezone"),
    ],
)
def test_create_lab_validation(
    client: TestClient, db: Connection, change: dict[str, str], code: str
) -> None:
    response = client.post("/v1/platform/labs", json=NEW_LAB | change, headers=_token(client, db))
    assert response.status_code == 422
    assert response.json()["code"] == code


def test_slug_must_be_unique(client: TestClient, db: Connection) -> None:
    make_lab(db, "tavnit")
    response = client.post("/v1/platform/labs", json=NEW_LAB, headers=_token(client, db))
    assert response.status_code == 409
    assert response.json()["code"] == "slug_taken"


def test_list_shows_staff_counts_without_staff_details(client: TestClient, db: Connection) -> None:
    lab = make_lab(db, "demo")
    make_user(db, lab, "a@demo-lab.example")
    make_user(db, lab, "b@demo-lab.example")
    labs = client.get("/v1/platform/labs", headers=_token(client, db)).json()
    assert [(item["slug"], item["staff_count"]) for item in labs] == [("demo", 2)]
    assert "email" not in labs[0]


def test_suspend_blocks_staff_sign_in_and_reactivate_restores_it(
    client: TestClient, db: Connection
) -> None:
    lab = make_lab(db, "demo")
    make_user(db, lab)
    headers = _token(client, db)
    lab_id = db.execute(text("SELECT id FROM labs")).scalar()

    suspended = client.post(
        f"/v1/platform/labs/{lab_id}/suspend", json={"reason": "Unpaid invoice"}, headers=headers
    )
    assert suspended.json()["status"] == "suspended"
    staff_sign_in = {"lab": "demo", "email": "ada@demo-lab.example", "password": PASSWORD}
    assert client.post("/v1/auth/sign-in", json=staff_sign_in).json()["code"] == "lab_unavailable"

    client.post(f"/v1/platform/labs/{lab_id}/reactivate", json={"reason": "Paid"}, headers=headers)
    assert client.post("/v1/auth/sign-in", json=staff_sign_in).status_code == 200
    assert {"platform.lab_suspended", "platform.lab_reactivated"} <= set(_actions(db))


# ── Close and reopen (decision 034) ──────────────────────────────────────
def test_close_needs_the_address_typed_then_locks_the_lab_and_reopen_undoes_it(
    client: TestClient, db: Connection
) -> None:
    lab = make_lab(db, "demo")
    make_user(db, lab)
    headers = _token(client, db)
    lab_id = db.execute(text("SELECT id FROM labs")).scalar()
    url = f"/v1/platform/labs/{lab_id}"
    staff_sign_in = {"lab": "demo", "email": "ada@demo-lab.example", "password": PASSWORD}

    wrong = client.post(
        f"{url}/close", json={"reason": "Lab stopped", "confirm_slug": "dem"}, headers=headers
    )
    assert (wrong.status_code, wrong.json()["field"]) == (422, "confirm_slug")

    closed = client.post(
        f"{url}/close", json={"reason": "Lab stopped", "confirm_slug": "demo"}, headers=headers
    ).json()
    assert closed["status"] == "closed"
    assert closed["closed_at"] is not None
    assert client.post("/v1/auth/sign-in", json=staff_sign_in).json()["code"] == "lab_unavailable"
    assert client.get("/v1/labs/demo/branding").json()["status"] == "closed"

    # A closed lab is an archive: no edits, no suspend or reactivate, just reopen.
    edit = client.patch(url, json={"name": "New name"}, headers=headers)
    assert edit.json()["code"] == "lab_closed"
    reactivate = client.post(f"{url}/reactivate", json={"reason": "Oops"}, headers=headers)
    assert reactivate.json()["code"] == "lab_closed"
    assert client.get(url, headers=headers).json()["name"] == "Demo Laboratory"

    reopened = client.post(f"{url}/reopen", json={"reason": "Closed by mistake"}, headers=headers)
    assert (reopened.json()["status"], reopened.json()["closed_at"]) == ("active", None)
    assert client.post("/v1/auth/sign-in", json=staff_sign_in).status_code == 200
    assert {"platform.lab_closed", "platform.lab_reopened"} <= set(_actions(db))


def test_a_suspended_lab_can_be_closed_and_its_address_is_never_reused(
    client: TestClient, db: Connection
) -> None:
    make_lab(db, "demo")
    headers = _token(client, db)
    lab_id = db.execute(text("SELECT id FROM labs")).scalar()
    client.post(f"/v1/platform/labs/{lab_id}/suspend", json={"reason": "Unpaid"}, headers=headers)
    closed = client.post(
        f"/v1/platform/labs/{lab_id}/close",
        json={"reason": "Never paid", "confirm_slug": "demo"},
        headers=headers,
    ).json()
    assert (closed["status"], closed["suspended_at"]) == ("closed", None)

    again = client.post("/v1/platform/labs", json={**NEW_LAB, "slug": "demo"}, headers=headers)

    assert again.json()["code"] == "slug_taken"
    assert "never reused" in again.json()["message"]
    # Names aren't unique: the same name with a new address is fine.
    fresh = client.post(
        "/v1/platform/labs",
        json={**NEW_LAB, "name": "Demo Laboratory", "slug": "demo-2"},
        headers=headers,
    )
    assert fresh.status_code == 201


def test_reopen_only_applies_to_a_closed_lab(client: TestClient, db: Connection) -> None:
    make_lab(db, "demo")
    headers = _token(client, db)
    lab_id = db.execute(text("SELECT id FROM labs")).scalar()
    response = client.post(
        f"/v1/platform/labs/{lab_id}/reopen", json={"reason": "Why not"}, headers=headers
    )
    assert response.status_code == 409


def test_edit_lab_records_before_and_after(client: TestClient, db: Connection) -> None:
    make_lab(db, "demo")
    lab_id = db.execute(text("SELECT id FROM labs")).scalar()
    response = client.patch(
        f"/v1/platform/labs/{lab_id}", json={"name": "Demo Lab Ikeja"}, headers=_token(client, db)
    )
    assert response.json()["name"] == "Demo Lab Ikeja"
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'platform.lab_updated'")
    ).one()
    assert entry.before == {"name": "Demo Laboratory"}
    assert entry.after == {"name": "Demo Lab Ikeja"}


# ── The invited Manager sets a password and signs in ─────────────────────
def test_invite_link_sets_the_first_password_once(client: TestClient, db: Connection) -> None:
    invite = client.post("/v1/platform/labs", json=NEW_LAB, headers=_token(client, db)).json()
    token = invite["invite_url"].split("#token=")[1]

    who = client.post("/v1/auth/link", json={"lab": "tavnit", "token": token}).json()
    assert who == {
        "purpose": "invite",
        "full_name": "Ifeoma Adeyemi",
        "email": "ifeoma@tavnit-labs.example",
        "lab_name": "Tavnit Labs",
    }

    short = client.post(
        "/v1/auth/set-password", json={"lab": "tavnit", "token": token, "password": "short"}
    )
    assert short.json()["code"] == "password_too_short"

    new_password = "a long first password for the lab"
    done = client.post(
        "/v1/auth/set-password", json={"lab": "tavnit", "token": token, "password": new_password}
    )
    assert done.status_code == 204
    again = client.post(
        "/v1/auth/set-password", json={"lab": "tavnit", "token": token, "password": new_password}
    )
    assert again.json()["code"] == "link_invalid"

    signed_in = client.post(
        "/v1/auth/sign-in",
        json={"lab": "tavnit", "email": "ifeoma@tavnit-labs.example", "password": new_password},
    )
    # A Manager's first sign-in goes on to set up two-step sign-in (decision 024).
    assert signed_in.status_code == 200
    assert signed_in.json()["step"] == "setup"
    assert "access_token" not in signed_in.json()


def test_invite_link_only_works_on_its_own_lab(client: TestClient, db: Connection) -> None:
    make_lab(db, "other")
    invite = client.post("/v1/platform/labs", json=NEW_LAB, headers=_token(client, db)).json()
    token = invite["invite_url"].split("#token=")[1]
    response = client.post("/v1/auth/link", json={"lab": "other", "token": token})
    assert response.json()["code"] == "link_invalid"


# ── Shared computers: 15 idle minutes, browser close (decision 030) ───────
def test_console_sessions_end_after_fifteen_idle_minutes(
    client: TestClient, db: Connection
) -> None:
    headers = _token(client, db)
    assert client.get("/v1/platform/labs", headers=headers).status_code == 200
    db.execute(text("UPDATE platform_sessions SET last_used_at = now() - interval '16 minutes'"))
    response = client.get("/v1/platform/labs", headers=headers)
    assert response.json()["code"] == "session_ended"
    live = "SELECT count(*) FROM platform_sessions WHERE revoked_at IS NULL"
    assert db.execute(text(live)).scalar() == 0


def test_the_console_cookie_dies_with_the_browser(client: TestClient, db: Connection) -> None:
    make_admin(db, totp_secret=SECRET)
    challenge = _sign_in(client)["challenge"]
    response = client.post(
        "/v1/platform/auth/verify", json={"challenge": challenge, "code": pyotp.TOTP(SECRET).now()}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "max-age" not in cookie and "expires" not in cookie
