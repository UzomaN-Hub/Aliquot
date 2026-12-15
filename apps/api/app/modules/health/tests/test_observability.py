"""Error tracking without personal data (decision 063, CLAUDE.md: no patient data in
Sentry)."""

from typing import Any

import pytest

from app.core import observability
from app.core.config import get_settings


def _event() -> dict[str, Any]:
    return {
        "user": {"id": "u1", "email": "ada@example.com", "ip_address": "10.0.0.1"},
        "breadcrumbs": {"values": [{"message": "Patient O'Brien registered"}]},
        "request": {
            "url": "https://api.example/v1/patients",
            "method": "POST",
            "data": {"surname": "O'Brien", "phone": "2348031234567"},
            "cookies": {"__Secure-refresh-demo": "token"},
            "query_string": "q=Brien",
            "headers": {"User-Agent": "Mozilla/5.0", "Authorization": "Bearer abc"},
            "env": {"REMOTE_ADDR": "10.0.0.1"},
        },
        "exception": {
            "values": [
                {
                    "type": "IntegrityError",
                    "value": "duplicate key: Key (email)=(ada@example.com) already exists; "
                    "call 0803 123 4567",
                    "stacktrace": {"frames": [{"function": "register", "vars": {"name": "Ada"}}]},
                }
            ]
        },
        "logentry": {"message": "Sent link to %s", "params": ["2348031234567"]},
        "message": "Lookup for ada@example.com failed",
    }


def test_nothing_personal_leaves_the_server() -> None:
    event = observability.scrub(_event())
    text = str(event)

    assert "user" not in event and "breadcrumbs" not in event
    assert event["request"]["headers"] == {"User-Agent": "Mozilla/5.0"}  # no token
    for gone in ("data", "cookies", "query_string", "env"):
        assert gone not in event["request"]
    assert "vars" not in event["exception"]["values"][0]["stacktrace"]["frames"][0]
    assert "params" not in event["logentry"]
    for secret in (
        "ada@example.com",
        "O'Brien",
        "Brien",
        "2348031234567",
        "0803 123 4567",
        "Bearer",
    ):
        assert secret not in text, secret
    assert event["exception"]["values"][0]["type"] == "IntegrityError"  # still useful
    assert "Key (email)=(…)" in event["exception"]["values"][0]["value"]


def test_without_a_dsn_sentry_stays_off() -> None:
    assert get_settings().sentry_dsn is None
    assert observability.init_sentry("api") is False


def test_with_a_dsn_the_privacy_settings_are_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """What Sentry is started with, checked without starting it (no network in tests)."""
    import sentry_sdk

    seen: dict[str, Any] = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: seen.update(options))
    monkeypatch.setenv("SENTRY_DSN", "https://public@sentry.example.invalid/1")
    get_settings.cache_clear()
    try:
        assert observability.init_sentry("worker") is True
    finally:
        monkeypatch.delenv("SENTRY_DSN")
        get_settings.cache_clear()

    assert seen["dsn"] == "https://public@sentry.example.invalid/1"
    assert seen["send_default_pii"] is False
    assert seen["include_local_variables"] is False
    assert seen["max_breadcrumbs"] == 0
    assert seen["max_request_body_size"] == "never"
    assert seen["server_name"] == "worker"
    assert seen["before_send"] is seen["before_send_transaction"]  # both scrubbed
