# 046: Branding and lab settings for the Manager

**Date:** 2026-12-09 · **Status:** Accepted

## Context
PAGES 32 lists a Branding and lab settings page; ROLES.md gives the Manager "branding, lab settings". FRONTEND §10: each lab brings its name, logo, address and signatories, and they appear on reports and public pages. Decisions 043 and 045 added two lab settings with defaults (link expiry 48 h, alert escalation 15 min) that nobody could change without database access. Until now only the platform console could edit a lab at all; the lab app's database role could read its own lab row and nothing more.

## Decision
- **Who:** the Manager only (403 for every other role), on their own lab only.
- **What the Manager edits:**
  - the details printed on reports: registered name, address, phone, email;
  - the **logo**;
  - up to **3 signatories** (name and title, e.g. "Dr Funmi Bello, Consultant Chemical Pathologist");
  - **patient link expiry** (1–168 hours, default 48);
  - **critical alert timing** (5–120 minutes per level, default 15).
- **What stays with the platform:** the lab's name, address (slug), status and timezone.
- **Database:** migration 0022 grants the app role UPDATE on exactly those columns (`legal_name`, `address`, `phone`, `email`, `logo_key`, `settings`, `updated_at`), under a policy limited to its own lab. A test proves the app role still can't change `name`, `slug`, `status` or `timezone`.
- **Logo:**
  - Uploaded as a file, up to 300 KB. Its type is judged by its **first bytes**, never its name: PNG or JPEG only.
  - **SVG is refused** because an SVG can carry script, and the logo is served from our own address.
  - Each upload gets a fresh storage key, so the public address `/v1/labs/{slug}/logo?v=…` changes with it and can be cached for a day.
  - Removing a logo keeps the file: reports already made used it.
  - The logo is public branding, the same as the lab's name on its sign-in page.
- **Every change is audited** with what it replaced: `lab.settings_updated` (before and after), `lab.logo_changed` and `lab.logo_removed`. Saving settings takes an Idempotency-Key.
- **Reports** print the signatories, with a line to sign above each name, below the verifying Chief Scientist. The verifier is always printed: they are the accountable person (ROLES.md).

## Alternatives considered
- **Let the Manager edit the lab's name too:** the name is how the platform and other labs know them, and it appears in every link. A rename is rare and goes through support.
- **Accept SVG logos and sanitise them:** sanitisers miss things. PNG and JPEG cover every real logo.
- **Signatures as images:** a pasted signature on a PDF is easy to copy and proves nothing. A typed name, title and the electronic verification record are honest about what they are.

## Consequences
- Labs can now see and set their alert timing and link expiry; decisions 043 and 045 read these values.
- The public branding response now carries `logo_version`, so the sign-in page and the patient result page can show the logo. Showing it there is a small follow-up; the settings page previews it now.
