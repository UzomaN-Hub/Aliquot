# 053: Home by role, starting with Front Desk

**Date:** 2026-12-10 · **Status:** Accepted

## Context
In the first full test Uzoma, signed in as Front Desk, couldn't find where to send a patient's results. The "Result link" existed, but only on each request's page, beside a released sample. To give results out, Front Desk had to remember who was waiting and search for each patient.

PAGES.md lists a **Home dashboard whose content changes by role** (page 9), but no stage of the build plan scheduled it, so Home only greeted the person.

## Decision
- **Front Desk's Home answers the three questions of the front desk**, newest work where it matters:
  - **Results ready to give out:** released in the last 3 days, newest first. Each row has *Print report* and *Result link*, and shows "Link made 10:32" once a working link exists, so nobody sends it twice by mistake. With no phone number on file, it says to add one.
  - **Samples to collect:** requested but not yet taken, oldest first.
  - **Waiting for payment:** not paid and not allowed to pay later, oldest first.
  - Each row opens the request, where everything else is done. Up to 30 rows per list. The page looks again every minute and when the tab comes back to the front.
- **The Manager sees the same lists**, since they cover the desk when needed (ROLES.md).
- **A `home` module that only reads.** `GET /v1/home/front-desk` gathers the lists through the samples, requests, patients and delivery services, in one lab-scoped transaction, and owns no tables. It has its own import-linter contract.
- **Three partial indexes** (migration 0024): `sample_events_released_idx`, `samples_awaiting_collection_idx`, `requests_awaiting_payment_idx`. Each holds only its slice of a large table, so it stays small however many samples a lab has. All three queries run in about 1 ms on the demo data. With only 11 requests, Postgres prefers the general requests index for now; it switches to the partial index as the table grows.
- Home for **scientists and Chief Scientists** (their section's queue, results to verify, open alerts) and the **Manager's figures for today** come next, on the same module.

## Alternatives considered
- **A "Ready to give out" page of its own.** One more top-bar link for Front Desk, when Home was empty and is the first page they see.
- **Mark a result as "handed over".** A new state to track, when the patient may collect the paper *and* get the link. A 3-day window keeps the list short without it, and the audit log already records each print and link.

## Consequences
- Front Desk works from Home: release at the bench → the row appears within a minute → Print or Result link.
- Sending by WhatsApp (messaging, Stage 10) will act on the same row.
- Tests: `home/tests/test_front_desk_home.py` (lists, link shown, unpaid and uncollected leave the lists, roles), `features/home/components/home.test.tsx`, `e2e/lab-request.spec.ts` (the released result appears on Home with its link).
