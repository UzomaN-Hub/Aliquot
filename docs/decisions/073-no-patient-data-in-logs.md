# 073: No patient data in logs, enforced at the source

**Date:** 2026-12-26 · **Status:** Accepted

## Context
CLAUDE.md: no patient data in URLs, logs, error messages or Sentry. TESTING.md §11 asks for a test that logs contain no patient names, phone numbers or results. Sentry already masks personal data before sending (decision 063); plain logs (Render's log stream on staging) had no such guard.

A review of every deliberate log line found good discipline: each writes ids or error *types* only. The gap was the **unexpected-error handler**. It logs the full error for support, and database errors quote values:
- `Key (lab_id, phone)=(…, 2348…) already exists`;
- `Failing row contains (…, O'Brien, Ada, F, 1966-03-10, 2348…)`, the whole row.

Writing the test also exposed why no test had noticed: Alembic's `env.py` called `fileConfig()` with its default `disable_existing_loggers=True`. The test database is migrated in-process, so every app logger was silenced for the whole test run. Nothing could be captured, good or bad.

## Decision
- **Mask at the source.** `install_log_scrubbing()` (in `core/observability.py`, called at API and worker start-up) installs a log-record factory. Every record, from any logger, is masked as it is created: emails, phone-like numbers, `Key (…)=(…)` values and `Failing row contains (…)` rows, in the message and in the error text that handlers print. If masking itself fails, the message is withheld rather than written raw.
- **The same `mask()` serves Sentry**, now with the failing-row rule too.
- **Alembic keeps existing loggers:** `fileConfig(..., disable_existing_loggers=False)`.
- **The test** (`delivery/tests/test_no_patient_data_in_logs.py`) runs a whole journey: registration, a request with clinical notes, a critical result (potassium 7.93), release, worker jobs, search by name and phone, the patient link, and a refused form full of patient data. It then provokes an unexpected database error quoting the patient. Every log record must be free of the name, phone (all forms), clinical notes and result value, while still showing the error's type and constraint for support.
  - **Proven:** with masking switched off, it fails, naming the name and phone.

## Alternatives considered
- **Never log exception text.** Support would lose the error type and location that make a fault fixable.
- **A filter on each handler.** Handlers differ between uvicorn, Celery and tests, and a new handler would be unguarded. A record factory covers them all.

## Consequences
- Masking is pattern-based. A name that an exception message quotes outside a database row would not be caught, so app code must keep writing ids, never people, in messages (already the case; the test guards the main path).
- Tests now see the app's logs again, which makes future logging tests possible.

## Correction (26 Dec 2026)
The first version replaced each record's `args` with `None` after masking the message. Uvicorn's access-log formatter unpacks `args`, so every access line failed to format and was lost (requests themselves were unaffected). The template and each argument are now masked separately and `args` keeps its shape (tuple or dict); numbers stay numbers. A test formats a scrubbed record with uvicorn's own `AccessFormatter`.
