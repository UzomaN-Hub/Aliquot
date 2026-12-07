# 043: Patient result links

**Date:** 2026-12-07 · **Status:** Accepted

## Context
FLOWS §7: a patient opens a link, enters the last 4 digits of their phone number, sees the result in the lab's branding, and downloads the PDF. Uzoma (6 Dec 2026) shortened the life of a link from 7 days to **48 hours**. WhatsApp delivery is Stage 10, but labs need to hand results over now, and the link itself is the hard, security-critical part. This is Stage 9, slice 3.

## Decision
- **Making a link.**
  - Front Desk or the Manager, for a released sample, from the request page (**Result link → Make the link**). The modal shows the link once, to copy, with its expiry.
  - The patient must have a phone number on file, because the link asks for its last 4 digits.
  - A new link for the same sample **revokes** the old one, so there's only ever one live link.
  - Audited as `result_link.created`.
- **The token.**
  - 32 random bytes (`secrets.token_urlsafe`), stored only as its **SHA-256**, like invite and reset tokens. The full link exists once, in the response.
  - For the same reason that response isn't stored for idempotent replay (it would put the token in the database). Making a link twice just makes a newer one.
- **The token rides in the URL fragment: `/r#<token>`.**
  - Browsers never send what follows `#` to any server. It stays out of Vercel and Render access logs, proxies, and the `Referer` header, and link-preview bots never see it.
  - The page reads it in the browser and sends it in a POST body.
- **Finding the lab.**
  - Before the digits, nothing says which lab a token belongs to. One definer function, `result_link_lab(token_hash)`, returns the lab id and nothing else (the same pattern as `public_lab_by_slug` and `outbox_claim_due`).
  - Everything after that runs inside the lab's transaction, under RLS.
- **Public API (no sign-in):**
  - `POST /v1/public/result-links/check` returns the lab's name and phone plus the link's state (ready, expired, replaced, locked, blocked, unavailable). It never returns anything about the patient.
  - `POST …/open` with the digits returns the results, plus a **15-minute grant**: a JWT with its own audience (`result-link`), so it can open this link's PDF and nothing else.
  - `POST …/pdf` with the grant returns the newest report as a download. It answers "still being prepared" until the worker has made it.
- **Wrong digits.**
  - Every try is audited (actor type `patient_link`), and is committed before the refusal is returned.
  - 5 wrong in a row: paused 30 minutes.
  - **10 wrong in all: the link is revoked for good** (`link_blocked`) and the lab sends a new one. This is added to FLOWS: 5-per-30-minutes over 48 hours would allow about 480 guesses at a 4-digit number, roughly a 1-in-20 chance for someone holding a forwarded link. A cap of 10 makes it 1 in 1,000.
  - Digits are compared in constant time.
- **Lab suspended or closed:** "Results from this lab aren't available right now" (FLOWS §1).
- **The page (PAGES 35–36).**
  - The sign-in frame, with the lab's name, a single line field for the digits, and the big pill. A clear page for each link state, with the lab's phone number.
  - After the digits, a phone-first results list: name, value, unit, flag letters, the normal range under each name, "Amended, was …", a short note on what H, L, CH and CL mean, and **Download PDF**.
  - The page keeps nothing: the grant lives in memory and is gone when the tab closes.
- **Expiry** comes from `labs.settings.link_expiry_hours` (default 48, clamped to between 1 hour and 7 days).

## Alternatives considered
- **Token in the path (`/r/<token>`):** simpler, but every server and proxy on the way logs it.
- **Date of birth instead of phone digits:** easier to guess or find. FLOWS chose the phone, and the phone is also where the link arrives.
- **A cookie session after the digits:** more state to secure and expire. A 15-minute grant held in memory is enough to read the page and download one PDF.
- **Keep 5-per-30-minutes forever:** see the guessing arithmetic above.

## Consequences
- Until Stage 10, staff copy the link into their own WhatsApp or SMS to the patient. Stage 10 sends it automatically, making the link at send time, since the raw token can't be recovered later.
- Doctor links (`audience = doctor`, FLOWS §8) reuse this table and pattern in Stage 10.
- Uzoma can change a lab's expiry in `labs.settings` until the Manager's settings page (PAGES 32) exposes it.
