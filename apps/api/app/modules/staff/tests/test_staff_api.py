"""Staff pages API (PAGES 27-28, FLOWS §2.5 and §11), against a real database.

Only Managers manage staff. Changing roles or sections, deactivating and resetting 2FA
all end the person's sessions at once; nothing is deleted; the lab always keeps an
active Manager; one-time links are never replayed.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import Connection, text

from app.core.ids import uuid7
from app.core.security import AccessClaims, create_access_token
from app.testing import PASSWORD, make_lab, make_user

LAB = "demo"


def _token(db: Connection, lab: UUID, user: UUID, roles: tuple[str, ...]) -> dict[str, str]:
    """A live session for `user` and its access token (skips sign-in and 2FA)."""
    session_id = uuid7()
    db.execute(
        text(
            "INSERT INTO sessions (id, lab_id, user_id, family_id, refresh_token_hash, expires_at) "
            "VALUES (:id, :lab, :user, :id, :hash, :exp)"
        ),
        {
            "id": session_id,
            "lab": lab,
            "user": user,
            "hash": f"test-{session_id}",
            "exp": datetime.now(UTC) + timedelta(days=1),
        },
    )
    claims = AccessClaims(user_id=user, lab_id=lab, session_id=session_id, roles=roles, sections=())
    return {"Authorization": f"Bearer {create_access_token(claims)}"}


def _key(n: int | str = 1) -> dict[str, str]:
    return {"Idempotency-Key": f"test-key-{n:0>8}"}


def _actions(db: Connection) -> list[str]:
    return list(db.execute(text("SELECT action FROM audit_log ORDER BY at, id")).scalars())


def _live_sessions(db: Connection, user: UUID) -> int:
    query = text("SELECT count(*) FROM sessions WHERE user_id = :u AND revoked_at IS NULL")
    return int(db.execute(query, {"u": user}).scalar() or 0)


@pytest.fixture
def lab(db: Connection) -> UUID:
    lab_id = make_lab(db, LAB)
    db.execute(
        text(
            "INSERT INTO lab_sections (lab_id, section) "
            "VALUES (:l, 'chem_path'), (:l, 'haematology')"
        ),
        {"l": lab_id},
    )
    return lab_id


@pytest.fixture
def manager(db: Connection, lab: UUID) -> UUID:
    return make_user(db, lab, "ifeoma@demo-lab.example", roles=("manager",), sections=())


@pytest.fixture
def as_manager(db: Connection, lab: UUID, manager: UUID) -> dict[str, str]:
    return _token(db, lab, manager, ("manager",))


@pytest.fixture
def scientist(db: Connection, lab: UUID) -> UUID:
    return make_user(db, lab, "tunde@demo-lab.example", roles=("lab_scientist",))


def _invite(client: TestClient, headers: dict[str, str], **body: object) -> Response:
    payload = {
        "full_name": "Amina Yusuf",
        "email": "Amina@Demo-Lab.example",
        "roles": ["chief_scientist"],
        "sections": ["haematology"],
    } | body
    return client.post("/v1/staff", json=payload, headers=headers | _key("invite"))


# ── Who may ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("role", ["chief_scientist", "lab_scientist", "front_desk"])
def test_only_managers_manage_staff(
    client: TestClient, db: Connection, lab: UUID, role: str
) -> None:
    user = make_user(db, lab, "someone@demo-lab.example", roles=(role,))
    headers = _token(db, lab, user, (role,))
    assert client.get("/v1/staff", headers=headers).json()["code"] == "not_allowed"
    assert _invite(client, headers).status_code == 403


def test_signed_out_people_get_nothing(client: TestClient, lab: UUID) -> None:
    assert client.get("/v1/staff").json()["code"] == "not_signed_in"


# ── List and invite ──────────────────────────────────────────────────────
def test_the_list_shows_roles_sections_status_and_2fa(
    client: TestClient, as_manager: dict[str, str], scientist: UUID
) -> None:
    people = {p["email"]: p for p in client.get("/v1/staff", headers=as_manager).json()}
    assert people["tunde@demo-lab.example"]["roles"] == ["lab_scientist"]
    assert people["tunde@demo-lab.example"]["sections"] == ["chem_path"]
    assert people["tunde@demo-lab.example"]["status"] == "active"
    assert people["ifeoma@demo-lab.example"]["two_factor"] is False


def test_staff_of_another_lab_are_invisible(
    client: TestClient, db: Connection, as_manager: dict[str, str]
) -> None:
    other = make_lab(db, "other")
    stranger = make_user(db, other, "x@other.example")
    emails = [p["email"] for p in client.get("/v1/staff", headers=as_manager).json()]
    assert "x@other.example" not in emails
    assert client.get(f"/v1/staff/{stranger}", headers=as_manager).status_code == 404


def test_invite_creates_an_invited_member_and_a_link_shown_once(
    client: TestClient, db: Connection, as_manager: dict[str, str]
) -> None:
    first = _invite(client, as_manager)

    assert first.status_code == 200
    body = first.json()
    assert body["member"]["email"] == "amina@demo-lab.example"  # stored lower case
    assert body["member"]["status"] == "invited"
    assert body["member"]["roles"] == ["chief_scientist"]
    assert "/l/demo/set-password#token=" in body["invite_url"]
    assert _actions(db) == ["staff.invited"]

    replay = _invite(client, as_manager)  # same key: a retry
    assert replay.json()["member"]["id"] == body["member"]["id"]
    assert replay.json()["invite_url"] is None  # the link is never handed out twice
    assert _actions(db) == ["staff.invited"]

    link = client.post(
        "/v1/auth/link", json={"lab": LAB, "token": body["invite_url"].split("#token=")[1]}
    )
    assert link.json()["full_name"] == "Amina Yusuf"


def test_an_email_is_used_once_per_lab(
    client: TestClient, as_manager: dict[str, str], scientist: UUID
) -> None:
    response = _invite(client, as_manager, email="TUNDE@demo-lab.example")
    assert response.status_code == 409
    assert response.json()["field"] == "email"


@pytest.mark.parametrize(
    ("roles", "sections", "code"),
    [
        (["lab_scientist"], [], "sections_required"),
        (["front_desk"], ["chem_path"], "sections_not_used"),
        (["chief_scientist"], ["microbiology"], "section_off"),  # not switched on here
    ],
)
def test_roles_and_sections_must_fit_together(
    client: TestClient,
    as_manager: dict[str, str],
    roles: list[str],
    sections: list[str],
    code: str,
) -> None:
    response = _invite(client, as_manager, roles=roles, sections=sections)
    assert response.status_code == 422
    assert response.json()["code"] == code


# ── Change roles and sections ────────────────────────────────────────────
def test_new_roles_apply_at_once_by_signing_them_out(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str], scientist: UUID
) -> None:
    their_token = _token(db, lab, scientist, ("lab_scientist",))
    assert client.get("/v1/auth/me", headers=their_token).status_code == 200

    response = client.patch(
        f"/v1/staff/{scientist}",
        json={"roles": ["chief_scientist"], "sections": ["chem_path", "haematology"]},
        headers=as_manager | _key(),
    )

    assert response.json()["roles"] == ["chief_scientist"]
    assert response.json()["sections"] == ["chem_path", "haematology"]
    assert client.get("/v1/auth/me", headers=their_token).json()["code"] == "session_ended"
    entry = db.execute(
        text("SELECT before, after FROM audit_log WHERE action = 'staff.updated'")
    ).one()
    assert entry.before["roles"] == ["lab_scientist"]
    assert entry.after["sessions_ended"] == 1


def test_a_name_change_keeps_them_signed_in(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str], scientist: UUID
) -> None:
    _token(db, lab, scientist, ("lab_scientist",))
    client.patch(f"/v1/staff/{scientist}", json={"full_name": "Tunde B."}, headers=as_manager)
    assert _live_sessions(db, scientist) == 1


def test_the_last_manager_keeps_the_manager_role(
    client: TestClient, manager: UUID, as_manager: dict[str, str]
) -> None:
    response = client.patch(
        f"/v1/staff/{manager}", json={"roles": ["front_desk"]}, headers=as_manager
    )
    assert response.json()["code"] == "last_manager"


# ── Someone leaves (decision 025) ────────────────────────────────────────
def test_deactivate_ends_everything_at_once_and_deletes_nothing(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str], scientist: UUID
) -> None:
    their_token = _token(db, lab, scientist, ("lab_scientist",))
    db.execute(
        text(
            "INSERT INTO recovery_codes (id, lab_id, user_id, code_hash) VALUES (:id, :l, :u, 'h1')"
        ),
        {"id": uuid7(), "l": lab, "u": scientist},
    )

    response = client.post(
        f"/v1/staff/{scientist}/deactivate",
        json={"reason": "Left the lab"},
        headers=as_manager | _key(),
    )

    assert response.json()["status"] == "deactivated"
    assert client.get("/v1/auth/me", headers=their_token).json()["code"] == "session_ended"
    signed_in = client.post(
        "/v1/auth/sign-in",
        json={"lab": LAB, "email": "tunde@demo-lab.example", "password": PASSWORD},
    )
    assert signed_in.json()["code"] == "invalid_credentials"  # no hint they were removed
    usable = "SELECT count(*) FROM recovery_codes WHERE used_at IS NULL AND revoked_at IS NULL"
    assert db.execute(text(usable)).scalar() == 0
    assert db.execute(text("SELECT count(*) FROM users WHERE id = :u"), {"u": scientist}).scalar()
    entry = db.execute(text("SELECT after FROM audit_log WHERE action = 'staff.deactivated'")).one()
    assert entry.after == {"reason": "Left the lab", "sessions_ended": 1}


def test_you_cannot_deactivate_yourself(
    client: TestClient, manager: UUID, as_manager: dict[str, str]
) -> None:
    response = client.post(
        f"/v1/staff/{manager}/deactivate", json={"reason": "Testing"}, headers=as_manager
    )
    assert response.json()["code"] == "not_on_yourself"


def test_one_of_two_managers_can_leave_but_never_both(
    client: TestClient, db: Connection, lab: UUID, manager: UUID, as_manager: dict[str, str]
) -> None:
    other = make_user(db, lab, "grace@demo-lab.example", roles=("manager",), sections=())
    left = client.post(f"/v1/staff/{other}/deactivate", json={"reason": "Left"}, headers=as_manager)
    assert left.json()["status"] == "deactivated"
    # Now Ifeoma is the last Manager: removing her role is refused.
    keep = client.patch(f"/v1/staff/{manager}", json={"roles": ["front_desk"]}, headers=as_manager)
    assert keep.json()["code"] == "last_manager"


def test_reactivate_is_a_fresh_start_with_a_new_link(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str]
) -> None:
    returning = make_user(
        db,
        lab,
        "musa@demo-lab.example",
        status="deactivated",
        totp_secret="JBSWY3DPEHPK3PXP",
        roles=("lab_scientist",),
    )

    response = client.post(
        f"/v1/staff/{returning}/reactivate",
        json={"reason": "Came back"},
        headers=as_manager | _key(),
    )

    body = response.json()
    assert body["member"]["status"] == "invited"
    assert body["member"]["two_factor"] is False
    assert "#token=" in body["invite_url"]
    row = db.execute(
        text("SELECT password_hash, totp_secret_enc FROM users WHERE id = :u"), {"u": returning}
    ).one()
    assert row.password_hash is None and row.totp_secret_enc is None


# ── Lost phone, new link ─────────────────────────────────────────────────
def test_reset_2fa_clears_it_and_signs_them_out(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str]
) -> None:
    chief = make_user(
        db,
        lab,
        "amina@demo-lab.example",
        roles=("chief_scientist",),
        totp_secret="JBSWY3DPEHPK3PXP",
    )
    _token(db, lab, chief, ("chief_scientist",))

    response = client.post(
        f"/v1/staff/{chief}/reset-2fa", json={"reason": "Lost phone"}, headers=as_manager
    )

    assert response.json()["two_factor"] is False
    assert _live_sessions(db, chief) == 0
    step = client.post(
        "/v1/auth/sign-in",
        json={"lab": LAB, "email": "amina@demo-lab.example", "password": PASSWORD},
    )
    assert step.json()["step"] == "setup"  # a new QR code next time


def test_a_new_invite_link_replaces_the_old_one(
    client: TestClient, as_manager: dict[str, str]
) -> None:
    invited = _invite(client, as_manager).json()
    old_token = invited["invite_url"].split("#token=")[1]

    fresh = client.post(
        f"/v1/staff/{invited['member']['id']}/invite-link", headers=as_manager | _key("again")
    )

    assert "#token=" in fresh.json()["invite_url"]
    old = client.post("/v1/auth/link", json={"lab": LAB, "token": old_token})
    assert old.json()["code"] == "link_invalid"


def test_a_new_link_is_only_for_people_who_have_not_joined(
    client: TestClient, as_manager: dict[str, str], scientist: UUID
) -> None:
    response = client.post(f"/v1/staff/{scientist}/invite-link", headers=as_manager)
    assert response.json()["code"] == "not_invited"


def test_the_form_offers_only_the_labs_sections(
    client: TestClient, as_manager: dict[str, str]
) -> None:
    sections = client.get("/v1/staff/sections", headers=as_manager).json()
    assert sections == ["chem_path", "haematology"]


def test_the_list_puts_active_people_first(
    client: TestClient, db: Connection, lab: UUID, as_manager: dict[str, str]
) -> None:
    make_user(db, lab, "aaron@demo-lab.example", status="deactivated")
    make_user(db, lab, "abby@demo-lab.example", status="invited", password_hash=None)
    statuses = [p["status"] for p in client.get("/v1/staff", headers=as_manager).json()]
    assert statuses == ["active", "invited", "deactivated"]
