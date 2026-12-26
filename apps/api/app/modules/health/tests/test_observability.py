"""Error tracking without personal data (decision 063, CLAUDE.md: no patient data in
Sentry)."""

import logging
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


def test_database_rows_quoted_in_errors_are_masked() -> None:
    """Postgres quotes the whole failing row in check and not-null errors (decision 073)."""
    raw = (
        'new row for relation "patients" violates check constraint "patients_dob"\n'
        "DETAIL:  Failing row contains (0193, O'Brien, Ada, F, 1966-03-10, 2348031234987).\n"
        "DETAIL:  Key (lab_id, phone)=(0193, 2348031234987) already exists."
    )
    masked = observability.mask(raw)
    assert "O'Brien" not in masked and "2348031234987" not in masked
    assert "Failing row contains (…)" in masked and "Key (lab_id, phone)=(…)" in masked
    assert 'violates check constraint "patients_dob"' in masked  # still useful for support


def test_scrubbed_records_keep_their_shape_for_uvicorns_access_log() -> None:
    """Uvicorn's access log unpacks record.args. Scrubbing once replaced args with None,
    which broke every access line (decision 073)."""
    from uvicorn.logging import AccessFormatter

    observability.install_log_scrubbing()
    record = logging.getLogger("uvicorn.access").makeRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", "/v1/patients?phone=2348031234987", "1.1", 200),
        None,
    )
    line = AccessFormatter('%(client_addr)s "%(request_line)s" %(status_code)s').format(record)
    assert "2348031234987" not in line and "[number]" in line
    assert line.endswith("200 OK")  # the status code stayed a number
