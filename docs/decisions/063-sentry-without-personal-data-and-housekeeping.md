# 063: Sentry without personal data, and daily housekeeping

**Date:** 2026-12-15 · **Status:** Accepted

## Context
The legal drafts (decision 062's PR #69) promise two things that weren't built yet:
- error reports that carry no personal data;
- automatic clean-up of records that aren't clinical (idempotency keys, finished jobs).

STACK.md lists Sentry for error tracking. CLAUDE.md: no patient data in URLs, logs, error messages or Sentry.

## Decision
- **Sentry, API and worker** (`core/observability.py`), using `sentry-sdk` 2.x. Version 3 renamed or removed the privacy options this relies on, so it's pinned below 3.
  - It's **off unless `SENTRY_DSN` is set** (local and tests never send).
  - Options: `send_default_pii=False`, no local variables, **no breadcrumbs**, **no request bodies**, 10% of requests traced, and the server named only "api" or "worker".
  - Every event passes through `scrub`:
    - it drops the user, cookies, query strings, environment and all headers except the browser's name, plus local variables in stack frames and log parameters;
    - it masks **emails**, **phone-like numbers** (8 or more digits) and the values in Postgres "Key (…)=(…)" details, in exception messages and log lines.
  - The error's type and where it happened stay, which is what fixing it needs.
- **Housekeeping** (migration 0031, `outbox.housekeeping`, Beat daily at 03:00 UTC) deletes:
  - lab and console **idempotency keys** older than 30 days (a key only needs to outlive a client's retries);
  - **finished outbox jobs** older than 30 days. **Failed** jobs stay for the console's count.
  - It runs across all labs through one SECURITY DEFINER function owned by the narrow lookup role, like `outbox_claim_due` (decision 040). That role gains read and delete on exactly those rows (a DELETE that filters a column needs a read policy too); the app role still can't delete them (tested).
  - Nothing clinical is ever touched.

## Alternatives considered
- **Sentry's server-side scrubbing only.** It depends on settings in Sentry's dashboard; scrubbing before sending means data never leaves.
- **Sending nothing but the error type.** Messages help fixing, and masking keeps them safe.
- **Deleting old keys inside each request.** That adds work to every write, and the worker already runs a daily clock.

## Consequences
- The legal drafts' promises are now true (README updated).
- Setting up Sentry needs Uzoma's free Sentry account: create a project, put its DSN in Render's environment for the API (the worker runs inside it on staging).
- Tests: `health/tests/test_observability.py` (nothing personal leaves; off without a DSN; privacy options on with one), `outbox/tests/test_housekeeping.py` (old keys and finished jobs go; recent ones, failed and waiting jobs stay; the app role can't delete).
