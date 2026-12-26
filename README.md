# Aliquot

A multi-tenant **Laboratory Information System** for Chemical Pathology, Haematology and Medical Microbiology: from patient registration at the front desk to a verified, branded result the patient opens on their phone.

**Live showcase:** [aliquot-labs.vercel.app](https://aliquot-labs.vercel.app), running on free tiers with fictional labs and patients. The API sleeps when idle, so the first request after a quiet spell takes about 30 seconds.

---

## What it does

A lab joins the platform and gets its own space at `/l/<lab>`, with its own branding, staff, catalogue and data, fully isolated from every other lab.

| Who | Does |
|---|---|
| **Front Desk** | Registers patients (with duplicate checks), makes requests, records payment, prints barcode labels, collects samples, gives patients their result link |
| **Lab Scientist** | Receives samples, works a live worklist (STAT first, then by due time), enters results; flags and calculated values appear as they type |
| **Chief Scientist** | Verifies and releases their section's results; acknowledges critical alerts; amends released results with a reason |
| **Manager** | Staff and roles, test catalogue, reference ranges, organisms and antibiotics, branding, the lab's public page, audit log, lab statements |
| **Patient** | Opens a secure, expiring link, confirms with phone digits, and sees or downloads the branded report |
| **Platform admin** | Creates and manages labs from a separate console, with no access to clinical data by design |

**Section by section**
- **Chemical Pathology:** numeric results with units, sex- and age-specific reference ranges, critical limits, and calculated values (eGFR CKD-EPI 2021, Friedewald LDL, anion gap).
- **Haematology:** full blood count with differential, blood film comments, ESR, blood group and genotype.
- **Medical Microbiology:** results staged over days (microscopy, Gram stain, culture, organism identification, antibiotic sensitivities), preliminary and final reports.

## Screens

All names, numbers and results are fictional.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/result-entry.png" alt="A Lab Scientist enters a fasting glucose of 1.9; the flag CL and a critical warning appear as they type"><br><sub><b>Result entry.</b> Flags appear with their letters as the scientist types; a critical value says to phone the doctor.</sub></td>
    <td width="50%"><img src="docs/screenshots/verified-and-released.png" alt="The Chief Scientist's review after verifying and releasing, showing who entered and who verified"><br><sub><b>Verify and release.</b> Only the section's Chief Scientist releases; who entered and who verified are recorded.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/manager-home.png" alt="The Manager's Home with today's figures and results ready to give out"><br><sub><b>Manager's Home.</b> Today's figures since the lab's midnight, and what's waiting.</sub></td>
    <td width="50%" align="center"><img src="docs/screenshots/patient-results-phone.png" alt="The patient's result page on a phone, showing an amended glucose with its flag and the reason" width="260"><br><sub><b>The patient's phone.</b> Results open from a secure, expiring link after the last digits of their phone.</sub></td>
  </tr>
</table>

## Engineering highlights

**Clinical safety**
- Results are **versioned, never updated in place**. Amendments add a version with a reason, and the report shows both.
- Units, reference ranges and prices are **snapshotted** at the moment of use, so a later catalogue change never rewrites history.
- Flags always carry their letters (H, L, CH, CL), never colour alone.
- Only a section's Chief Scientists verify and release; Lab Scientists never do.
- Nothing clinical is hard-deleted. The **audit log is append-only** and written in the same transaction as the change.

**Multi-tenancy and security**
- Every lab-owned table carries `lab_id`, with **Postgres row-level security enabled and forced**, and tenant-safe composite foreign keys. The lab comes only from the signed token, never from the URL or body.
- A test calls **every endpoint that takes an id** as another lab and as another section, and fails if anything gets through ([decision 072](docs/decisions/072-isolation-sweep-every-endpoint.md)).
- Argon2 passwords; two-step sign-in for Managers and Chief Scientists; refresh-token rotation with reuse detection; sign-out after 5 idle minutes, including on return to a sleeping tab.
- Uploaded pictures are **rebuilt from their pixels**, so nothing hidden in a file is stored ([decision 068](docs/decisions/068-uploaded-pictures-rebuilt-from-pixels.md)).
- **No patient data in logs or error reports**: every log record is masked as it is created, and Sentry events are scrubbed before they leave ([decisions 063](docs/decisions/063-sentry-without-personal-data-and-housekeeping.md), [073](docs/decisions/073-no-patient-data-in-logs.md)).
- Security headers everywhere; gitleaks, pip-audit, pnpm audit, CodeQL and Semgrep run on every pull request and nightly.

**Architecture**
- **Modular monolith:** business rules live only in services, routers parse and respond, SQL lives only in repositories. 21 import-linter contracts enforce the module boundaries.
- **Side effects go through an outbox** and Celery workers: PDFs, critical-alert escalation, statements. Nothing slow runs inside a request.
- Every write accepts an `Idempotency-Key`, and every background job is idempotent.
- Money is stored in integer kobo; times are stored in UTC and shown in the lab's timezone.

## Measured, not assumed

| Test | Result |
|---|---|
| Every screen's queries on **1,000,000 samples / 5.58M results** (20 labs) | All 28 screens under 50 ms with indexes; two slow queries found and fixed (69 ms → 1 ms) |
| **200 staff working for 30 minutes** (k6) | p95 **132 ms**, 0.001% failed |
| **10,000 sign-ins in 60 seconds** | No hangs or crashes, 9,064 clean refusals, colleagues unaffected, one session per sign-in |
| Page speed under Lighthouse's slow-4G throttling | Landing paints in 1.2 s, the lab's page in 0.8 s; layout shift ≤ 0.008; per-page JS budgets enforced on every PR ([decision 074](docs/decisions/074-performance-budgets-measured-in-playwright.md)) |

Full results: [`docs/performance.md`](docs/performance.md).

**Tests:** 370+ backend tests (pytest, against real Postgres with RLS), 250+ web unit tests (Vitest), and 19 Playwright suites in Chromium, Firefox and WebKit. They include a check that side-by-side form fields line up on every form, and performance budgets enforced on every pull request.

## Architecture

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| W[Next.js 16 web<br/>Vercel]
  W -->|/api/v1 proxy| A[FastAPI API<br/>Render]
  A --> P[(Postgres<br/>RLS forced)]
  A --> O[Outbox table]
  O --> C[Celery worker + Beat]
  C --> P
  C --> S[(Private S3 bucket<br/>PDFs, pictures)]
  A --> S
  A -.->|errors, scrubbed| E[Sentry]
  C --> R[(Redis)]
```

| Layer | Tools |
|---|---|
| Web | Next.js 16 (App Router, Cache Components), TypeScript, Tailwind CSS, TanStack Query, Zustand, React Hook Form + Zod |
| API | FastAPI, Python 3.13, SQLAlchemy 2 (async), Alembic, Pydantic v2, PyJWT, Argon2 |
| Jobs | Celery + Beat, Redis, transactional outbox |
| Data | PostgreSQL with forced row-level security; S3-compatible storage |
| Documents | WeasyPrint branded PDFs, Code 128 barcode labels |
| Quality | pytest, Vitest, Playwright, k6, Ruff, mypy (strict), import-linter, ESLint, CodeQL, Semgrep, gitleaks |

## Running it locally

Requirements: Docker Desktop, Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22 with pnpm.

```bash
# Database and Redis (from the repo root; first time: copy infra/.env.example to infra/.env)
docker compose -f infra/docker-compose.yml up -d

# API (from apps/api; first time: uv sync, then copy .env.example to .env)
uv run python -m app.scripts.dev_db      # migrate and seed the fictional Tavnit Labs
uv run fastapi dev                       # http://localhost:8000/health

# Web (from apps/web; first time: pnpm install, then copy .env.example to .env.local)
pnpm dev                                 # http://localhost:3000/l/tavnit
```

Checks: `uv run pytest`, `uv run ruff check .`, `uv run mypy .`, `uv run lint-imports` (API) · `pnpm test`, `pnpm lint`, `pnpm typecheck` (web) · `pnpm e2e --project=chromium` (browsers).

## Documentation

Every decision with a trade-off is written down, with its context, the alternatives considered and the consequences.

| | |
|---|---|
| [`docs/case-study.md`](docs/case-study.md) | The problem, the constraints, and seven hard problems with the evidence behind each fix |
| [`docs/decisions/`](docs/decisions/) | 76 decision records (e.g. [tenancy and database roles](docs/decisions/012-database-roles-and-tenant-setting.md), [outbox and worker](docs/decisions/040-outbox-and-worker.md), [idle sign-out](docs/decisions/070-five-idle-minutes-and-check-on-return.md)) |
| [`docs/learning/`](docs/learning/) | Plain-language notes on each technique, pointing to where it is used |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`SCHEMA.md`](docs/SCHEMA.md) | Modules, tenancy, jobs; tables and indexes |
| [`docs/FLOWS.md`](docs/FLOWS.md) · [`ROLES.md`](docs/ROLES.md) | Every flow step by step; the permission matrix |
| [`docs/TESTING.md`](docs/TESTING.md) · [`performance.md`](docs/performance.md) | Test strategy and measured results |
| [`docs/legal/`](docs/legal/) | Terms, privacy policy, data processing agreement, retention and breach-response policies |

## Status

v1 is complete and runs as a public showcase on free tiers ([decision 066](docs/decisions/066-portfolio-first-on-free-tiers.md)). A production launch, with paid always-on hosting, a custom domain, Cloudflare R2 storage and a legal review, is planned once the project is funded.

## Author

Built by **Uzoma** ([@UzomaN-Hub](https://github.com/UzomaN-Hub)), a full-stack developer and medical laboratory scientist.
