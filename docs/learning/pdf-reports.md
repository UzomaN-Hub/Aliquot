# PDF reports: templates, WeasyPrint, storage and fingerprints

**Where it's used:**
- `apps/api/app/modules/delivery/` (`service.py` makes and opens reports, `pdf.py` renders, `templates/report.html`, `fonts/`);
- `apps/api/app/core/storage.py` (local folder, or any S3-compatible bucket: Supabase Storage now, Cloudflare R2 later);
- `apps/api/app/scripts/report_preview.py` (a fictional report, to look at the design);
- `apps/web/src/features/delivery/` (the report list and the in-app viewer).

Decision 041. Builds on [background-jobs.md](background-jobs.md).

## 1. HTML in, PDF out
We write the report as an ordinary web page (HTML and CSS), then a library lays it out on A4 pages.

**Jinja2** fills the template: `{{ patient.name }}` becomes the name. Its **autoescape** is on. A name like `O'Brien` or a clinical note containing `<b>` is printed as text and can never become markup. A test checks exactly that.

**WeasyPrint** turns the HTML into a PDF. It understands print CSS a browser screen doesn't need:
- `@page { size: A4; margin: … }` for the paper;
- `@bottom-right { content: "Page " counter(page) " of " counter(pages) }`;
- `position: running(...)` with `element(...)`, which repeats an element (lab no. and name) at the foot of every page.

**Why not a headless browser?** Chrome can print PDFs too, but it adds a ~300 MB browser to the server and uses far more memory per PDF.

### Template inheritance (decision 059)
Two kinds of report share most of the page. Jinja's `{% extends %}` lets `report.html` (chemistry, haematology) and `micro_report.html` (microbiology) both start from `_base.html`, which holds the letterhead, patient and sample facts, the preliminary/amended notices and the signatories. Each child fills only `{% block results %}` and `{% block sign %}` (and extra CSS in `{% block extra_style %}`). Change the letterhead once; both reports follow.

## 2. The Linux libraries catch
WeasyPrint uses **Pango**, a text-layout library from the Linux world. Linux servers and CI install it with one `apt-get` line (see the Dockerfile and `ci.yml`). Windows doesn't have it, and installing it means about 400 MB of extra software. So:
- `pdf.py` imports WeasyPrint only when actually making a PDF, and the rest of the app runs fine on Windows;
- tests on your laptop capture the **HTML** the engine would get and check that instead;
- the real-PDF test runs in CI, where `REQUIRE_PDF_ENGINE=1` makes it fail rather than skip;
- to *look* at a report, run the preview inside the API's Docker image (CLAUDE.md commands). The container starts, writes `apps/api/.storage/preview.pdf`, and stops.

## 3. Fonts on paper
The PDF embeds the same fonts as the app, so a printed 0 never looks like an O. Two traps we hit:
- **Names.** We first called the fonts "Sans" and "Mono". Linux's font system already uses those names as aliases for its default fonts, so the body quietly printed in DejaVu. Real names ("Atkinson Hyperlegible Next") fixed it. Lesson: always look at the output.
- **Missing characters.** Atkinson has no micro sign `µ` (U+00B5), used in µmol/L. It has the Greek letter mu `μ` (U+03BC), which looks the same, so we print that. A test checks that every character in the default catalogue exists in our fonts, so a new unit can't print as an empty box.

## 4. Why store the PDF at all?
- A released report is a **record**: what the doctor got must stay exactly that, even if the lab later changes its logo or wording.
- It's made **once**, by the worker, and then served cheaply.
- WhatsApp (Stage 10) needs a file it can fetch.

An amendment never overwrites: it makes **version 2**, marked "Amended report", and version 1 stays.

## 5. Object storage: S3-compatible (Supabase now, R2 later)
**Update (decision 069):** R2 needs a card Cloudflare accepts, so the showcase uses **Supabase Storage**, which speaks the same S3 language. The code takes an endpoint and region (`S3_ENDPOINT_URL`, `S3_REGION`), so switching to R2 later is a settings change. Path-style addresses (`endpoint/bucket/key`) work on both.

PDFs don't belong in the database. Big files make backups slow and the database expensive. **Object storage** is a huge folder in the cloud, where you put and get files by **key**: `labs/<lab>/reports/<sample>/v1-<event>.pdf`.

**Cloudflare R2** speaks the same language (API) as Amazon S3, so we use **boto3**, the standard S3 library, pointed at R2. Unlike S3, R2 doesn't charge when files are downloaded.

The bucket is **private**. Nobody gets a public link; the API reads the file and checks who is asking first.

Locally, `STORAGE_BACKEND=local` uses a folder (`apps/api/.storage`, gitignored) with the same two functions, `put` and `get`. Production refuses to start without R2, because a server's own disk is wiped on every deploy.

## 6. Fingerprints (SHA-256)
When a PDF is stored, we keep its **SHA-256 hash**: a 64-character fingerprint of its exact bytes. Change one byte and the fingerprint changes completely. Every time a report is opened, the API re-computes it and compares. If someone altered the file in storage, the report is refused instead of shown. A test does exactly that tampering.

## 7. Idempotent again
The outbox event's id is stored with the report (`source_event_id`, unique). If the worker runs the same job twice, the second run sees the report already exists and stops. See [background-jobs.md](background-jobs.md).

## 8. Showing it in the app
Staff open a report on its own page. The browser fetches the PDF with the sign-in token (a plain link can't carry it), gets a **Blob** (the file in memory), and makes a temporary `blob:` address for a frame. The address is released when you leave the page. The API sends `Cache-Control: no-store`, so the browser doesn't keep a copy, and records every opening in the audit log.

**Try it:**
- Release a sample. With the worker running (CLAUDE.md commands) the Report section shows "Final report" a few seconds later.
- On Windows the worker can't make the PDF, so it shows "couldn't be made" after the retries. Use the Docker preview to see the design.
