# 041: Result reports as stored PDFs

**Date:** 2026-12-06 · **Status:** Accepted

## Context
FLOWS §5.4: "On release: PDF generated". FLOWS §5.5: an amendment notifies "Amended result". SCOPE: a branded PDF slip. Decision 040 gave us the outbox and worker to make it outside the Chief Scientist's click. This is Stage 9, slice 2.

Uzoma asked why PDFs are stored rather than made fresh at every request. Stored, because:
- **A report is a medical record.** What the doctor received on 6 December must stay exactly that. A PDF regenerated later would quietly pick up a new logo, address or wording.
- **Cost.** A PDF takes a second or two and real memory to make. It is made once, then served cheaply many times.
- **WhatsApp needs a file to fetch** when it sends a document (Stage 10).

## Decision
- **New module `delivery`.** It holds reports now; patient links and messages join it later. Its handler `make_report` runs on `results.released` and `results.amended`.
- **Content.** The handler reads the results fresh through `results.report_sheet`, the same sheet the review screen uses. The version shown to staff and the version printed can never drift apart. It also uses:
  - `samples.for_report`: no section check, because no person is asking; the lab's RLS still applies;
  - `requests.for_report`, `patients.patient_for_label` and `tenants.letterhead`.
- **Design** (no approved reference yet, so it follows DESIGN.md):
  - A4, white paper.
  - Lab name in Instrument Serif, with a contact line and the logo if one is set.
  - Section title, with **Final report** or **Amended report** (Eosin).
  - A facts grid: patient, sex and age, DOB, lab no., hospital no., sample and specimen, requesting doctor, collected / received / released, priority, clinical details.
  - One table per test: result in Atkinson Mono, the **flag letters** (CH/CL in Eosin, never colour alone), unit and reference range.
  - Calculated values marked "calculated". A value that wasn't calculated says why.
  - Amended values show "Amended, was 6.5", with the reason, who amended and when.
  - Who entered, who verified and released.
  - Every page carries "lab no. · patient name" and "Page n of N".
  - The template doesn't claim anything the system can't know: no "critical results were phoned", and no legal "valid without signature".
- **Fonts.**
  - The three app fonts ship with the API (OFL licences beside them). Atkinson keeps 0/O and 1/l apart on paper too.
  - Font families have their full names. Naming them "Sans" or "Mono" collided with the Linux font system's own aliases, and the body silently printed in the fallback font. The preview caught it.
  - The micro sign µ (missing from the fonts) prints as Greek μ, which looks identical.
  - DejaVu is installed as the fallback font for anything else.
  - A test checks that every character in the default catalogue is covered.
- **Versions.**
  - Release makes version 1 (`final`), and each amendment makes the next (`amended`).
  - Nothing is replaced or deleted (`reports_pdf`: SELECT and INSERT only).
  - `source_event_id` is unique, so a repeated job adds nothing.
- **Integrity.** The SHA-256 of each file is stored. Opening a report re-hashes it and refuses a file that changed in storage.
- **Storage (`app/core/storage.py`).**
  - A local folder (`STORAGE_DIR`, gitignored) in development and tests.
  - **Cloudflare R2** through boto3 when deployed.
  - Keys are made of ids only and validated, so they can't escape the folder.
  - Production refuses to start without R2, because a server's own disk is wiped on every deploy.
- **Who opens reports (ROLES.md "View results"):**
  - the Manager (all sections) and the section's scientists;
  - **not** Front Desk ("status only") and not other sections.
  - Every opening is audited (`report.opened`).
  - The PDF is served through the API with `no-store`, and shown **inside the app** in a frame. The browser holds it only as a short-lived in-memory address, released when you leave the page.
- **The PDF engine (WeasyPrint)** needs Linux text libraries (Pango):
  - they are in the Dockerfile and in CI, where a required real-PDF test runs;
  - on a Windows laptop nothing is installed. Tests capture the HTML instead, and `app.scripts.report_preview` renders a fictional report inside the API image for design checks.

## Alternatives considered
- **Generate on every request:** loses the "what was sent" record, and costs CPU each time (see Context).
- **A headless browser (Playwright/Chromium) for PDFs:** pixel-perfect HTML, but a ~300 MB browser in the server image and much more memory per PDF. WeasyPrint is in STACK.md, small, and made for print (page counters, running footers).
- **Public or signed R2 URLs for staff:** links can be forwarded. Serving through the API keeps the role check and the audit on every opening. Signed URLs arrive only where needed (WhatsApp, Stage 10) and expire in minutes.
- **Installing GTK on Windows (MSYS2):** about 400 MB on the laptop just to run one test locally. Uzoma preferred not to, and CI plus the Docker preview cover it.

## Consequences
- Staging makes no PDFs until a worker exists there (Stage 15). Until then the review page says "Making the report".
- Before the worker reaches staging, R2 must be set up: an account, a private bucket, and an API token with read/write on that bucket only. The keys go into Render, never into the repo.
- Branding (logo upload, signatories) is the Manager's branding page, still to come. The report already shows a logo when `logo_key` is set.
- Open question for Uzoma: should Front Desk be able to print a released report for a walk-in patient? ROLES.md says "status only" today.
