"""Two-step sign-in for lab staff (decision 024), against a real database.

Managers and Chief Scientists always need a code; others only when the lab requires
it or they turned it on. Codes can't be replayed, five wrong tries lock code entry,
and a challenge only works at the lab that issued it.
"""

import time
from uuid import UUID

import pyotp
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, text

from app.core.platform_security import create_mfa_challenge
from app.core.security import decode_access_token
from app.testing import PASSWORD, make_admin, make_lab, make_user

SECRET = pyotp.random_base32()
EMAIL = "ifeoma@demo-lab.example"


def _code(secret: str = SECRET, *, next_code: bool = False) -> str:
    return pyotp.TOTP(secret).at(time.time() + (30 if next_code else 0))


def _sign_in(client: TestClient, lab: str = "demo", email: str = EMAIL) -> Response:
    return client.post("/v1/auth/sign-in", json={"lab": lab, "email": email, "password": PASSWORD})


def _challenge(client: TestClient, lab: str = "demo", email: str = EMAIL) -> str:
    body = _sign_in(client, lab, email).json()
    assert body["step"] in ("verify", "setup"), body
    return str(body["challenge"])


def _verify(client: TestClient, challenge: str, code: str, lab: str = "demo") -> Response:
    return client.post("/v1/auth/verify", json={"lab": lab, "challenge": challenge, "code": code})


def _recover(client: TestClient, challenge: str, recovery_code: str) -> Response:
    return client.post(
        "/v1/auth/recover",
        json={"lab": "demo", "challenge": challenge, "recovery_code": recovery_code},
    )


def _actions(db: Connection) -> list[str]:
    return list(db.execute(text("SELECT action FROM audit_log ORDER BY at, id")).scalars())


@pytest.fixture
def lab(db: Connection) -> UUID:
    return make_lab(db, "demo")


@pytest.fixture
def manager(db: Connection, lab: UUID) -> UUID:
    """A Manager whose two-step sign-in is already on."""
    return make_user(db, lab, EMAIL, roles=("manager",), sections=(), totp_secret=SECRET)


def _set_up(client: TestClient) -> tuple[str, list[str]]:
    """First sign-in of a Manager without 2FA: scan, confirm. Returns (secret, codes)."""
    step = _sign_in(client).json()
    secret = step["setup"]["secret"]
    body = _verify(client, step["challenge"], _code(secret)).json()
    return secret, body["recovery_codes"]


# ── Who needs a code ──────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("roles", "required"),
    [(("manager",), False), (("chief_scientist",), False), (("lab_scientist",), True)],
)
def test_managers_chief_scientists_and_required_staff_get_a_code_step(
    client: TestClient, db: Connection, lab: UUID, roles: tuple[str, ...], required: bool
) -> None:
    make_user(db, lab, EMAIL, roles=roles, totp_required=required)

    response = _sign_in(client)

    assert response.status_code == 200
    body = response.json()
    assert body["step"] == "setup"
    assert "access_token" not in body
    assert "set-cookie" not in response.headers  # no session before the code
    assert response.headers["cache-control"] == "no-store"
    assert db.execute(text("SELECT count(*) FROM sessions")).scalar() == 0


def test_lab_scientists_without_2fa_still_sign_in_with_a_password(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    make_user(db, lab, EMAIL, roles=("lab_scientist",))
    body = _sign_in(client).json()
    assert "step" not in body
    assert body["access_token"]


def test_anyone_who_turned_2fa_on_needs_the_code(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    make_user(db, lab, EMAIL, roles=("front_desk",), sections=(), totp_secret=SECRET)
    assert _sign_in(client).json()["step"] == "verify"


def test_wrong_password_never_reaches_the_code_step(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    response = client.post(
        "/v1/auth/sign-in", json={"lab": "demo", "email": EMAIL, "password": "wrong password"}
    )
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"
    assert "challenge" not in response.json()


# ── First time: set up ────────────────────────────────────────────────────
def test_setup_saves_nothing_until_a_code_confirms_the_phone(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    make_user(db, lab, EMAIL, roles=("manager",), sections=())
    step = _sign_in(client).json()

    assert step["setup"]["qr_image"].startswith("data:image/svg+xml")
    assert step["setup"]["otpauth_uri"].startswith("otpauth://totp/Demo%20Laboratory:")
    assert db.execute(text("SELECT totp_secret_enc FROM users")).scalar() is None

    wrong = _verify(client, step["challenge"], "000000")
    assert wrong.json()["code"] == "code_invalid"
    assert db.execute(text("SELECT totp_secret_enc FROM users")).scalar() is None


def test_setup_turns_2fa_on_signs_in_and_hands_out_recovery_codes_once(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    make_user(db, lab, EMAIL, roles=("manager",), sections=())
    step = _sign_in(client).json()
    secret = step["setup"]["secret"]

    response = _verify(client, step["challenge"], _code(secret))

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["roles"] == ["manager"]
    claims = decode_access_token(body["access_token"])
    assert claims is not None and claims.lab_id == lab
    assert "__Secure-refresh-demo=" in response.headers["set-cookie"]
    assert response.headers["cache-control"] == "no-store"

    codes = body["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    stored = list(db.execute(text("SELECT code_hash FROM recovery_codes")).scalars())
    assert len(stored) == 10
    assert not set(codes) & set(stored)  # only hashes are kept

    stored_secret = db.execute(text("SELECT totp_secret_enc FROM users")).scalar()
    assert stored_secret and secret not in stored_secret  # encrypted at rest
    assert _actions(db) == ["auth.2fa_enabled"]

    # From now on: the code step, not setup.
    assert _sign_in(client).json()["step"] == "verify"


def test_recovery_codes_cannot_stand_in_during_setup(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    make_user(db, lab, EMAIL, roles=("manager",), sections=())
    challenge = _challenge(client)
    response = _recover(client, challenge, "ABCD-EFGH-JKMN-PQRS")
    assert response.json()["code"] == "challenge_expired"


# ── Every time after ──────────────────────────────────────────────────────
def test_the_code_signs_in_and_is_audited(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    response = _verify(client, _challenge(client), _code())

    assert response.status_code == 200
    body = response.json()
    assert body["recovery_codes"] is None
    assert body["recovery_codes_left"] is None
    assert db.execute(text("SELECT count(*) FROM sessions")).scalar() == 1
    assert db.execute(text("SELECT last_login_at IS NOT NULL FROM users")).scalar()
    assert _actions(db) == ["auth.sign_in"]


def test_a_code_cannot_be_used_twice(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    code = _code()
    assert _verify(client, _challenge(client), code).status_code == 200
    again = _verify(client, _challenge(client), code)
    assert again.status_code == 401
    assert again.json()["code"] == "code_invalid"
    assert again.json()["field"] == "code"


def test_five_wrong_codes_lock_code_entry(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    challenge = _challenge(client)
    for _ in range(4):
        assert _verify(client, challenge, "000000").json()["code"] == "code_invalid"
    locked = _verify(client, challenge, "000000")
    assert locked.status_code == 429
    assert locked.json()["code"] == "too_many_attempts"

    # Even the right code waits out the lock.
    assert _verify(client, challenge, _code()).json()["code"] == "too_many_attempts"
    assert _actions(db).count("auth.code_failed") == 5
    assert db.execute(text("SELECT count(*) FROM sessions")).scalar() == 0


def test_a_challenge_only_works_at_its_own_lab(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    other = make_lab(db, "other")
    make_user(db, other, EMAIL, roles=("manager",), sections=(), totp_secret=SECRET)

    response = _verify(client, _challenge(client, "demo"), _code(), lab="other")

    assert response.json()["code"] == "challenge_expired"
    assert db.execute(text("SELECT count(*) FROM sessions")).scalar() == 0


def test_forged_and_console_challenges_are_refused(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    admin_id = make_admin(db, totp_secret=SECRET)
    for challenge in ("x" * 40, create_mfa_challenge(admin_id), create_mfa_challenge(manager)):
        assert _verify(client, challenge, _code()).json()["code"] == "challenge_expired"


def test_a_challenge_is_not_an_access_token(client: TestClient, lab: UUID, manager: UUID) -> None:
    challenge = _challenge(client)
    response = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {challenge}"})
    assert response.status_code == 401


def test_deactivated_between_steps_cannot_finish(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    challenge = _challenge(client)
    db.execute(text("UPDATE users SET status = 'deactivated'"))
    assert _verify(client, challenge, _code()).json()["code"] == "challenge_expired"


# ── Recovery codes ────────────────────────────────────────────────────────
def test_a_recovery_code_signs_in_once(client: TestClient, db: Connection, lab: UUID) -> None:
    make_user(db, lab, EMAIL, roles=("manager",), sections=())
    _, codes = _set_up(client)
    typed = codes[0].lower().replace("-", " ")  # as typed from paper

    response = _recover(client, _challenge(client), typed)

    assert response.status_code == 200
    assert response.json()["recovery_codes_left"] == 9
    assert "__Secure-refresh-demo=" in response.headers["set-cookie"]
    assert _actions(db)[-1] == "auth.sign_in_recovery_code"

    again = _recover(client, _challenge(client), codes[0])
    assert again.status_code == 401
    assert again.json()["code"] == "recovery_code_invalid"
    assert again.json()["field"] == "recovery_code"


def test_wrong_recovery_codes_share_the_lock(
    client: TestClient, db: Connection, lab: UUID, manager: UUID
) -> None:
    challenge = _challenge(client)
    for _ in range(3):
        _verify(client, challenge, "000000")
    _recover(client, challenge, "ABCD-EFGH-JKMN-PQRS")
    locked = _recover(client, challenge, "not a code at all")
    assert locked.json()["code"] == "too_many_attempts"
    assert _actions(db).count("auth.recovery_code_failed") == 2


def test_recovery_codes_stay_inside_their_lab(
    app_db: Connection, db: Connection, client: TestClient, lab: UUID
) -> None:
    other = make_lab(db, "other")
    make_user(db, lab, EMAIL, roles=("manager",), sections=())
    _set_up(client)

    with app_db.begin():
        app_db.execute(
            text("SELECT set_config('app.current_lab_id', :id, true)"), {"id": str(other)}
        )
        assert app_db.execute(text("SELECT count(*) FROM recovery_codes")).scalar() == 0
    with app_db.begin():
        app_db.execute(text("SELECT set_config('app.current_lab_id', :id, true)"), {"id": str(lab)})
        assert app_db.execute(text("SELECT count(*) FROM recovery_codes")).scalar() == 10
