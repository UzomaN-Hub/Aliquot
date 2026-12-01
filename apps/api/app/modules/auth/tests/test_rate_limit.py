"""Sign-in rate limits (decision 026), against real Postgres and real Redis.

Five wrong passwords for one email from one IP, or twenty from one IP across emails,
block sign-in for up to 10 minutes (counted from the first wrong try). Redis counts
first, without touching the database; when Redis is down, the audit log is counted
instead, so the limit never switches off.
"""

import os
from collections.abc import Iterator
from uuid import UUID

import pytest
import redis
from fastapi.testclient import TestClient
from httpx2 import Response
from pydantic import SecretStr
from sqlalchemy import Connection, text

from app.core import rate_limit
from app.core.config import get_settings
from app.testing import PASSWORD, make_lab, make_user

EMAIL = "ada@demo-lab.example"
WRONG = "not the password"
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
SECRET = "proxy-secret-for-tests"  # test-only


def _sign_in(
    client: TestClient, password: str = WRONG, email: str = EMAIL, ip: str = ""
) -> Response:
    # With an IP, the request looks as if it came through our web proxy.
    headers = {"x-aliquot-client-ip": ip, "x-aliquot-proxy-secret": SECRET} if ip else {}
    return client.post(
        "/v1/auth/sign-in",
        json={"lab": "demo", "email": email, "password": password},
        headers=headers,
    )


def _actions(db: Connection, action: str) -> int:
    query = text("SELECT count(*) FROM audit_log WHERE action = :a")
    return int(db.execute(query, {"a": action}).scalar() or 0)


@pytest.fixture
def lab(db: Connection, monkeypatch: pytest.MonkeyPatch) -> UUID:
    monkeypatch.setattr(get_settings(), "proxy_secret", SecretStr(SECRET))
    lab_id = make_lab(db, "demo")
    make_user(db, lab_id, EMAIL)
    return lab_id


@pytest.fixture
def with_redis(monkeypatch: pytest.MonkeyPatch) -> Iterator[redis.Redis]:
    store = redis.Redis.from_url(TEST_REDIS_URL)
    store.flushdb()
    monkeypatch.setattr(get_settings(), "redis_url", TEST_REDIS_URL)
    rate_limit.reset_for_tests()
    yield store
    store.flushdb()
    store.close()


def _blocked(response: Response) -> bool:
    return response.status_code == 429 and response.json()["code"] == "too_many_sign_in_attempts"


# ── Both stores behave the same ────────────────────────────────────────────
@pytest.mark.parametrize("store", ["redis", "database"])
def test_five_wrong_passwords_block_even_the_right_one(
    client: TestClient, db: Connection, lab: UUID, store: str, request: pytest.FixtureRequest
) -> None:
    if store == "redis":
        request.getfixturevalue("with_redis")
    for _ in range(5):
        assert _sign_in(client, ip="203.0.113.7").json()["code"] == "invalid_credentials"

    blocked = _sign_in(client, PASSWORD, ip="203.0.113.7")

    assert _blocked(blocked)
    assert "Wait up to 10 minutes" in blocked.json()["message"]
    assert db.execute(text("SELECT count(*) FROM sessions")).scalar() == 0


@pytest.mark.parametrize("store", ["redis", "database"])
def test_the_limit_is_per_email_and_ip(
    client: TestClient, db: Connection, lab: UUID, store: str, request: pytest.FixtureRequest
) -> None:
    if store == "redis":
        request.getfixturevalue("with_redis")
    make_user(db, lab, "grace@demo-lab.example")
    for _ in range(5):
        _sign_in(client, ip="203.0.113.7")

    # The same person from another network, and a colleague on the same network,
    # aren't punished for someone else's guessing.
    assert _sign_in(client, PASSWORD, ip="198.51.100.4").status_code == 200
    assert _sign_in(client, PASSWORD, "grace@demo-lab.example", "203.0.113.7").status_code == 200


@pytest.mark.parametrize("store", ["redis", "database"])
def test_one_ip_trying_many_accounts_is_blocked(
    client: TestClient, lab: UUID, store: str, request: pytest.FixtureRequest
) -> None:
    if store == "redis":
        request.getfixturevalue("with_redis")
    for n in range(20):  # one guess each on 20 different accounts
        _sign_in(client, email=f"person{n}@demo-lab.example", ip="203.0.113.7")
    assert _blocked(_sign_in(client, PASSWORD, ip="203.0.113.7"))


# ── Redis ──────────────────────────────────────────────────────────────────
def test_with_redis_blocked_attempts_never_reach_the_database(
    client: TestClient, db: Connection, lab: UUID, with_redis: redis.Redis
) -> None:
    for _ in range(5):
        _sign_in(client, ip="203.0.113.7")
    before = _actions(db, "auth.sign_in_failed")
    for _ in range(10):
        assert _blocked(_sign_in(client, ip="203.0.113.7"))
    assert _actions(db, "auth.sign_in_failed") == before  # nothing written
    assert _actions(db, "auth.sign_in_blocked") == 0


def test_with_redis_counters_expire_after_10_minutes_and_hide_the_email(
    client: TestClient, lab: UUID, with_redis: redis.Redis
) -> None:
    _sign_in(client, ip="203.0.113.7")
    keys = [key.decode() if isinstance(key, bytes) else key for key in with_redis.keys("signin:*")]
    assert len(keys) == 2
    assert not any("ada" in key for key in keys)  # emails are hashed in keys
    for key in keys:
        assert 9 * 60 < with_redis.ttl(key) <= 10 * 60


def test_a_right_password_resets_the_count(
    client: TestClient, lab: UUID, with_redis: redis.Redis
) -> None:
    for _ in range(4):
        _sign_in(client, ip="203.0.113.7")
    assert _sign_in(client, PASSWORD, ip="203.0.113.7").status_code == 200
    for _ in range(4):
        _sign_in(client, ip="203.0.113.7")
    assert _sign_in(client, PASSWORD, ip="203.0.113.7").status_code == 200


# ── Redis down: the database takes over ────────────────────────────────────
def test_when_redis_is_down_the_database_still_blocks(
    client: TestClient, db: Connection, lab: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "redis_url", "redis://127.0.0.1:1/0")  # nothing there
    rate_limit.reset_for_tests()

    for _ in range(5):
        assert _sign_in(client, ip="203.0.113.7").json()["code"] == "invalid_credentials"
    assert _blocked(_sign_in(client, PASSWORD, ip="203.0.113.7"))
    assert _actions(db, "auth.sign_in_blocked") == 1


def test_database_count_only_looks_back_10_minutes(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    for _ in range(5):
        _sign_in(client, ip="203.0.113.7")
    db.execute(text("UPDATE audit_log SET at = at - interval '11 minutes'"))
    assert _sign_in(client, PASSWORD, ip="203.0.113.7").status_code == 200


# ── Whose IP is it? ────────────────────────────────────────────────────────
def test_a_forwarded_ip_counts_only_with_the_proxy_secret(
    client: TestClient, db: Connection, lab: UUID
) -> None:
    forged = {"x-aliquot-client-ip": "198.51.100.99", "x-aliquot-proxy-secret": "guessed"}
    client.post(
        "/v1/auth/sign-in",
        json={"lab": "demo", "email": EMAIL, "password": "wrong"},
        headers=forged,
    )
    _sign_in(client, ip="203.0.113.7")

    ips = list(db.execute(text("SELECT host(ip) FROM audit_log ORDER BY at")).scalars())
    # Forged: the direct connection is used (the test client has no IP, so none).
    assert ips == [None, "203.0.113.7"]
