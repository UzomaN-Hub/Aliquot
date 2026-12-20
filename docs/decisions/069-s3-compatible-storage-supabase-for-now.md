# 069: S3-compatible storage: Supabase Storage now, Cloudflare R2 later

**Date:** 2026-12-20 · **Status:** Accepted (refines decision 041)

## Context
Decision 041 chose Cloudflare R2 for PDFs and pictures (no egress fees, S3-compatible). R2 needs a payment card on file even within its free allowance, and Cloudflare doesn't accept the card types available to the project (decision 066: free tiers only).

A server's own disk isn't an option for staging:
- Render's free disk is wiped on every deploy.
- A missing report PDF is **refused, not re-made** (`delivery/service.py`): each report is a sealed medico-legal record with a SHA-256 fingerprint.

So every deploy would lose every report, logo and background.

## Decision
- **Storage takes any S3-compatible bucket.** `STORAGE_BACKEND=s3` with `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`. Path-style addresses work on both stores. The settings refuse to start with any value missing or a non-`https` endpoint, and production refuses anything but `s3`.
- **The showcase uses Supabase Storage:**
  - free, no card;
  - the same provider and EU region as the database;
  - a **private** bucket `aliquot-files`, with S3 access keys kept only in Render's environment.
- **R2 once funded:** set its endpoint (`https://<account>.r2.cloudflarestorage.com`) and region `auto`, then copy the files across. No code change.
- The `R2_*` settings are renamed `S3_*`. Nothing deployed used them yet.

## Alternatives considered
- **Render's disk.** Wiped on every deploy; reports would become unopenable.
- **A paid virtual dollar card for R2.** It costs money (decision 066).
- **Files in a database table.** It would need a new table with row security, makes the database grow with every PDF, and isn't how files are served at scale.

## Consequences
- **Free plan limits:** 1 GB of files holds around 10,000 report PDFs, far more than the demo labs need. Supabase pauses inactive free projects, as it already does for the database.
- **Downloads are metered** on Supabase, not on R2. That's fine for a showcase, and it's the main reason R2 stays the production plan.
- `docs/legal/sub-processors.md` lists Supabase for files, with Cloudflare R2 moved to "planned".
- Tests: `core/tests/test_storage.py` (production refuses local storage; `s3` refuses missing settings and plain `http`; the client uses the configured endpoint, region and path-style addresses).
