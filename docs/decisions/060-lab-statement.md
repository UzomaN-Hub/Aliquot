# 060: The lab statement

**Date:** 2026-12-11 · **Status:** Accepted

## Context
Uzoma (6 Dec 2026) wants a Manager-only **lab statement**, a bank-statement-style record of what the lab did, for audits and when the law asks. The Manager chooses a period and sections, as a **summary** (counts) or **detailed** (every sample with its patient). His rules:
- the Manager's authenticator code to make one;
- it's read **on screen in the app**, not saved to the device;
- a **download** needs the code again **and a written reason**, kept in the audit log;
- **no email at all**.

Patient data leaving the system is the main breach risk (NDPA 2023: the lab is the controller).

## Decision
- **Asking:** `POST /v1/statements` (Manager only) with the period (at most a year), the sections the lab has on, summary or detailed, and the **authenticator code**.
  - The code is checked by `auth.confirm_code`: the same rules as sign-in (a code works once, one step of clock drift, five wrong tries lock code entry for 15 minutes).
  - A wrong try is committed before the error is raised, so it counts.
  - Because a code works once, a repeated request is refused rather than duplicated. That's why this endpoint ignores the Idempotency-Key.
- **Made by the worker** (outbox event `statement.requested`), because a busy month is thousands of rows.
  - It gathers samples received, rejected and released in the period, in the lab's timezone, and alerts raised.
  - Then it counts per section: received, rejected with reasons, released, tests released by code, **median turnaround** (received to released) and critical results (and how many were acknowledged). A *detailed* statement adds one line per sample: when, lab number, barcode, patient, sex and age, tests, clinical details, outcome, criticals.
  - It stores the data (JSON) and a PDF with its SHA-256, landscape A4, **watermarked on every page** with the lab, "confidential", who it was made for and when.
- **Reading:** `GET /v1/statements/{id}`, Manager only; **every opening of a ready statement is audited**.
  - The screen shows a faint repeated **watermark** with the reader's name and the time.
  - The browser doesn't cache it (`gcTime: 0`, no refetch on focus, so focus doesn't count as extra openings).
  - We're honest in the decision: a screen can't stop a photo or screenshot. The watermark says whose it was.
- **Downloading:** `POST /v1/statements/{id}/download` with the code again and a reason of at least 10 characters.
  - It's audited as "Downloaded a lab statement" with the reason.
  - The stored PDF is checked against its fingerprint before it's sent, with `Cache-Control: no-store`.
- **Table `statements`** (migration 0030, forced RLS): what was asked, by whom and when; status (pending, ready, failed); data; PDF key and fingerprint. Checks: a ready statement has its data, file and time; the period is at most a year. Only the worker's bookkeeping columns can be updated.
  - **Index `critical_alerts_raised_idx`** for counting alerts by time. Samples use `sample_events_status_at_idx` (decision 054).
- **Where:** `/l/<lab>/statements`, linked from the Manager's Home ("Today so far … lab statements"). The audit log has a new area, *Lab statements*.

## Alternatives considered
- **Email the statement or a link.** Uzoma ruled email out.
- **Build it inside the request.** It would time out for a big lab, and it's a side effect that belongs to the worker (CLAUDE.md).
- **Generate a fresh PDF per download, watermarked with the downloader.** That needs the PDF engine in the request or a second worker round-trip. Only the Manager downloads; the PDF names who it was made for, and the audit log names who took it out and why.

## Consequences
- Stage 15's statement is done. Still in Stage 15: the n8n daily report (needs an n8n setup from Uzoma) and the first paid deploy.
- The terms (Stage 17) must say that downloading patient data needs a recorded reason (memory: legal pages owed).
- Tests: `statements/tests/test_statements.py` (code first, a wrong one refused; the worker fills it; detailed has patients and summary doesn't; viewing audited; download needs the code and a reason, is audited, and is a PDF with no-store; Manager only; the period checked), `features/statements/components/statements.test.tsx`, and `e2e/lab-statement.spec.ts`.
