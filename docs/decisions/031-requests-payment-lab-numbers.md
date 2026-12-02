# 031 — Requests: copied prices, payment states, lab numbers that never repeat

**Date:** 2026-12-02 · **Status:** Accepted

## Context
FLOWS §3: front desk picks the requesting doctor, the tests and the priority, confirms payment, and the system gives a lab number. Money and identity are where lab systems usually go wrong:
- a price edited later changes old bills;
- two desks get the same number;
- "paid" gets recorded without who, how or when;
- patients on HMOs or corporate accounts need to be served before they pay.

## Decision
- **Tables (migration 0010):** `doctors`, `requests`, `request_items`, `lab_no_counters`. All lab-owned (RLS forced, composite FKs), no DELETE.
- **Doctors** are optional (walk-ins are "self-referred"). Front desk finds them by name or facility (trigram, like patients) or adds one. The same phone returns the existing doctor rather than a copy.
- **Only offered, priced tests** can be requested. Each item **copies** the test's price, code and name at that moment. The total is the sum of the copies, so editing the catalogue later never changes a request.
- **Payment states:** `awaiting` → `paid`, or `awaiting` → `pay_later` → `paid`.
  - **Paid:** Front Desk, with the method (cash, transfer, POS) and the **exact total**, which must match the request's, so nobody records against an amount they weren't shown. Who and when are recorded too.
  - **Pay later:** only a **Manager** (FLOWS §3), with a reason such as the HMO name. Settling later is the same "paid" action.
  - The database itself insists: `paid` ⇔ method, time and person are all set; `pay_later` ⇔ a reason is set.
- **Lab numbers:** `YYMMDD-NNNN` (e.g. `261202-0042`), in the lab's timezone.
  - The counter is one row per lab per day, bumped by a single `INSERT … ON CONFLICT DO UPDATE … RETURNING` statement, so concurrent desks queue on the row lock and never collide. Tested with eight at once.
  - Section prefixes (CP, HM, MB) go on **sample barcodes** (next slice), because one request can span sections.
- **Who:** Front Desk makes requests and records payment. A Manager allows pay later. Everyone signed in can read a request: scientists need the clinical details.
- **Privacy:** clinical details travel only in request bodies. The request page's address is its id.

## Alternatives considered
- **Price looked up from the catalogue when shown:** history would change whenever prices do.
- **A Postgres SEQUENCE per lab:** sequences can't reset per day without extra jobs, and numbers can skip.
- **Front Desk chooses "pay later" themselves:** FLOWS gives that decision to the Manager.
- **A required doctor:** walk-ins would need a fake "Self" doctor.

## Consequences
- 9,999 requests per lab per day is the ceiling (a CHECK enforces it). Far above any single lab's volume.
- Cancelling a request (before collection) and refunds aren't in this slice. They'll be a status change, never a delete.
