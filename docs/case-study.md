# Case study: building a safe, multi-tenant laboratory information system

## The problem
Many medical laboratories still run on paper request forms, handwritten worksheets and results read out over the phone. Errors creep in at every hand-off: the wrong patient, a transcription slip, a critical potassium that waits until someone happens to look. Commercial systems exist, but they are priced and built for large hospitals.

Aliquot is a laboratory information system for the three core sections, Chemical Pathology, Haematology and Medical Microbiology, offered as a service that many labs share while each lab's data stays completely its own. It was designed by a medical laboratory scientist, so the workflows follow how a bench actually runs: STAT samples first, a Chief Scientist's verification before anything leaves the lab, and microbiology results that grow over several days.

## Constraints that shaped the design
- **A result is a medico-legal record.** It can never be silently changed, and every change needs a reason and an audit trail.
- **Many labs, one system.** One lab must never see another's patients, through any endpoint, ever.
- **Shared computers at the bench.** Staff step away to attend to patients, so sessions must end and screens must clear on their own.
- **Patients on phones, often on slow networks.** Results go out as a secure, expiring link, not an attachment.
- **No budget for production hosting yet.** v1 had to be complete and proven on free tiers (decision 066).

## Approach
- **A modular monolith** (FastAPI, Postgres, Celery) rather than microservices: one deployable unit, with module boundaries enforced by 21 import-linter contracts. Rules live in services, SQL in repositories, and modules talk only through services or events.
- **Isolation in the database, not just the code:** every lab-owned table has row-level security *forced*, and the lab id comes only from the signed token.
- **Clinical rules as data structures:** results are versioned rows; reference ranges, units and prices are copied onto each result and request when used.
- **Side effects through an outbox:** PDFs, alert escalations and statements are written as events in the same transaction as the change, then handled by idempotent workers.
- **Decisions written down:** 76 decision records, each with its context, the alternatives and the consequences.

## Hard problems, and what the evidence showed

### 1. Proving that no endpoint leaks another lab's data
Module tests checked isolation one feature at a time, but nothing proved that *every* endpoint did. A new test reads the API's own OpenAPI document, builds a real lab through the API and calls every id-based endpoint as a second lab. It checks that the first lab is unchanged afterwards, and runs a control from inside the first lab to prove the ids are real. It found one endpoint answering "empty list" where all others answered "not found". No data had leaked, but the inconsistency was fixed. A new endpoint that skips the check now fails the build (decision 072).

### 2. A login storm that could lock everyone out
A load test sent 10,000 sign-ins in 60 seconds. The first run failed badly: 2,643 attempts hung for 30 seconds, and staff who were already signed in stalled too. The cause was Argon2, which is deliberately slow, running on the event loop inside an open database transaction, with no limit on waiting. The fix moved hashing to worker threads within a few slots, taken before any transaction, with a quick "try again in a few seconds" when none frees up. On the rerun, nothing hung, 9,064 attempts were refused cleanly, colleagues were unaffected, and the database held exactly one session per successful sign-in (decision 067).

### 3. Queries that are fast with 100 rows and slow with a million
A seed generates 1,000,000 samples and 5.58 million results across 20 labs. Every screen's real queries are then captured and explained (`EXPLAIN ANALYZE`) under the same row-level security the screen uses. Two queries read whole tables: the bench home page (69 ms → 1 ms with a covering partial index) and the barcode scan. Both were invisible on small data. The check runs nightly in CI (decision 064).

### 4. A tab that stayed signed in after the laptop slept
On a staging test, a quiet tab was still signed in on return. Browsers slow or stop timers in background tabs and on sleeping laptops, and the first mouse movement on return counted as "activity" *before* the idle clock checked the time. The server was safe, since the next request was refused, but yesterday's screen stayed readable. The time is now checked first on every movement and whenever a tab returns; sign-out clears the screen in every tab before telling the server; and the idle limit dropped from 15 to 5 minutes (decision 070).

### 5. Files that are pictures *and* something else
Upload checks looked at a file's first bytes. But a file can begin like a real PNG and carry a script or an archive after it. Every uploaded picture is now decoded and saved afresh from its pixels alone, which also drops camera GPS data and refuses image bombs (decision 068). When a library advisory later affected TIFF decoding, a test proved Aliquot never decodes TIFF, so the exception could be documented with confidence.

### 6. Patient data in logs, and a test suite that couldn't see logs
Writing the "no patient data in logs" test exposed two problems. The unexpected-error handler logged database errors verbatim, and Postgres quotes whole rows in them ("Failing row contains (…, surname, phone…)"). And Alembic's logging set-up had silently disabled every app logger during tests. Every log record is now masked as it is created, Alembic keeps existing loggers, and a test runs a full patient journey plus a provoked database error to prove nothing personal is logged. With masking switched off, the test fails (decision 073).

### 7. Checks that pass or fail by luck are bugs too
A check that sometimes fails teaches people to ignore it, so each flaky one was traced to its cause and fixed, not retried:
- **The JavaScript budget** counted the landing's animation code, which loads on demand, only when it happened to finish before the network went quiet. It now measures first-load JavaScript only.
- **An authenticator-code test** handed out a code that could expire in the moment before the server checked it, roughly 1 run in several hundred.
- **A form-alignment test** relied on a background tab's heartbeat, which WebKit throttles. It now navigates the way a person does, through in-app links.

Each guard was also shown to fail when the bug it guards against is put back.

## Results
- **v1 complete:** all three sections, six roles, branded PDF reports, secure patient links, critical-alert escalation, audit log, lab statements and a platform console.
- **Performance:** every screen under 50 ms on 1M samples; 200 concurrent staff at p95 132 ms; zero layout shift.
- **Tests:** 370+ backend tests against real Postgres, 250+ web unit tests, 19 Playwright suites across three browsers; security scanners and performance budgets on every pull request.

## What's next
- **Production on paid hosting** (always-on API and worker, Cloudflare R2, a custom domain) and a legal review, once funded.
- **Lighter forms:** replacing Zod with `zod/mini` on the client would save about 45 KB per form page. Shortening the staff screens' request chain would improve their first paint.
- **Messaging:** automated WhatsApp and SMS delivery once the lab's business number is verified. Today the lab sends the link from its own WhatsApp.
- **Quality control:** Levey-Jennings charts and Westgard rules for daily QC.
