"""Error tracking with Sentry (decision 063).

CLAUDE.md: no patient data in URLs, logs, error messages or Sentry. Sentry is told to
send nothing personal by default, and every event passes through `scrub` on its way:
- no request bodies, cookies, query strings or headers (only the browser's name);
- no user, no local variables, no breadcrumbs (the trail of earlier log lines);
- emails, phone-like numbers and the values in database error details are masked in
  error messages, in case a message ever quoted one.
Without SENTRY_DSN (local, tests) nothing is set up at all.

Logs get the same masking (decision 073): `install_log_scrubbing` cleans every log
record as it's made, message and error text alike, wherever it is then written.
"""

import logging
import re
from typing import TYPE_CHECKING, Any, cast

from app.core.config import get_settings

if TYPE_CHECKING:
    from sentry_sdk.types import Event as SentryEvent
    from sentry_sdk.types import Hint

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DIGITS = re.compile(r"\+?\d[\d\s-]{6,}\d")  # phone-like runs of 8+ digits
_DETAIL = re.compile(r"(Key \([^)]*\)=)\([^)]*\)")  # Postgres "Key (email)=(x@y.z)"
# Postgres check and not-null failures quote the whole row: names, dates, phones.
_FAILING_ROW = re.compile(r"(Failing row contains )\(.*\)")
_KEEP_HEADERS = {"user-agent"}

Event = dict[str, Any]


def mask(text: str) -> str:
    text = _FAILING_ROW.sub(r"\1(…)", text)
    text = _DETAIL.sub(r"\1(…)", text)
    text = _EMAIL.sub("[email]", text)
    return _DIGITS.sub("[number]", text)


_scrubbing_installed = False


def install_log_scrubbing() -> None:
    """Mask personal data in every log record, from any logger, as it is created
    (decision 073). Database errors quote values ("Key (phone)=(…)", "Failing row
    contains (…)"), and an unexpected error's full text is logged for support, so it is
    masked here, before any handler or log service sees it. Safe to call twice."""
    global _scrubbing_installed
    if _scrubbing_installed:
        return
    _scrubbing_installed = True
    original = logging.getLogRecordFactory()

    def masked(value: Any) -> Any:
        # Numbers stay numbers (%d, status codes); anything else is printed as text
        # anyway, so it's masked as text.
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return mask(value if isinstance(value, str) else str(value))

    def scrubbed(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = original(*args, **kwargs)
        try:
            # The template and each argument are masked separately, and `args` keeps
            # its shape: formatters such as uvicorn's access log unpack it.
            if isinstance(record.msg, str):
                record.msg = mask(record.msg)
            if isinstance(record.args, tuple):
                record.args = tuple(masked(value) for value in record.args)
            elif isinstance(record.args, dict):
                record.args = {key: masked(value) for key, value in record.args.items()}
            if record.exc_info and record.exc_info[0] is not None:
                # Handlers print exc_text when it's set, instead of the raw error.
                record.exc_text = mask(logging.Formatter().formatException(record.exc_info))
        except Exception:  # noqa: BLE001  # scrubbing must never break logging itself
            record.msg, record.args = "[log message withheld]", ()
        return record

    logging.setLogRecordFactory(scrubbed)


def scrub(event: Event, _hint: Any = None) -> Event:
    """Remove or mask anything personal before an event leaves the server."""
    event.pop("user", None)
    event.pop("breadcrumbs", None)
    request = event.get("request")
    if isinstance(request, dict):
        for field in ("data", "cookies", "query_string", "env"):
            request.pop(field, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {k: v for k, v in headers.items() if k.lower() in _KEEP_HEADERS}
    for exception in (event.get("exception") or {}).get("values") or []:
        if isinstance(exception.get("value"), str):
            exception["value"] = mask(exception["value"])
        for frame in (exception.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        for field in ("message", "formatted"):
            if isinstance(logentry.get(field), str):
                logentry[field] = mask(logentry[field])
        logentry.pop("params", None)
    if isinstance(event.get("message"), str):
        event["message"] = mask(event["message"])
    return event


def _before_send(event: "SentryEvent", _hint: "Hint") -> "SentryEvent | None":
    return cast("SentryEvent", scrub(cast(Event, event)))


def init_sentry(component: str) -> bool:
    """Start Sentry for the API or the worker. Returns whether it was started."""
    settings = get_settings()
    if settings.sentry_dsn is None:
        return False
    import sentry_sdk  # only where it is used

    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.environment,
        server_name=component,  # "api" or "worker", never a machine name
        send_default_pii=False,
        include_local_variables=False,
        max_breadcrumbs=0,
        max_request_body_size="never",
        traces_sample_rate=settings.sentry_traces_rate,
        before_send=_before_send,
        before_send_transaction=_before_send,
    )
    return True
