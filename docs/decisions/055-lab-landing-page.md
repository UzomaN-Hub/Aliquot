# 055: A public landing page for every lab

**Date:** 2026-12-11 · **Status:** Accepted

## Context
Uzoma (11 Dec): every lab should get a landing page when it joins the system. "It's just a page": a little about the lab, a background image, mission, vision and a statement, then a **Sign in** button that takes every member of staff to their own portal. Setting it up shouldn't take more than an hour; templates are welcome.

The lab's address (`/l/<lab>`) was the staff Home, behind sign-in. A visitor typing the lab's address saw a sign-in redirect, not the lab.

## Decision
- **The lab's address is its public landing page; staff Home moves to `/l/<lab>/home`.**
  - After sign-in staff land on `/home`; the top bar's wordmark and Home link point there.
  - Any other `/l/<lab>/…` page still needs sign-in.
- **Every lab has a page from the day it joins.** Before the Manager writes anything it shows the lab's name, its colours and **Sign in**. There's no separate "create the landing page" step.
- **Three templates** share the same parts:
  - **Classic:** the picture full-bleed behind the name, darkened by the scrim; Prussian without a picture.
  - **Split:** words on the left, the picture on the right.
  - **Simple:** a picture band on top, then one column.
  - The parts are the name and statement, **Sign in**, About us / Our mission / Our vision (only those written), and the lab's contact details with "Powered by {platform}".
  - Only design tokens and our fonts are used: a lab chooses a layout, not colours or fonts, so every page stays legible and accessible.
- **The Manager edits it** at Settings → Landing page (`/settings/landing`):
  - the layout, a statement (160 characters), About (1,200), Mission and Vision (400 each), and a picture (PNG or JPEG, 3 MB; judged by its first bytes, SVG refused).
  - Text is plain and shown as text, never HTML. Blank hides a part.
  - Every change is audited ("Changed the lab's landing page", in plain sentences, decision 052).
  - "View the page" opens a new tab, so the Manager never leaves the app (decision 051).
- **Stored in `labs.settings → landing`.** It's read in public through a new SECURITY DEFINER function `public_lab_landing` (migration 0026). It returns only the name, status, logo, the lab's own contact details and the landing content. Signatories, timings and everything else in `labs` stay private.
- **A suspended or closed lab** keeps its page, without Sign in: it says the lab is unavailable or has closed. Search engines are told not to index it.
- **Cached for 5 minutes**, like the sign-in page's branding: an edit shows within 5 minutes.

## Alternatives considered
- **Landing at `/l/<lab>/about`, Home stays at `/l/<lab>`.** The lab's own address would still be a staff page. With subdomains or a custom domain (`starklabs.example`), the root must be the public face.
- **Free-form page builder or custom colours.** Weeks of work and pages that break the design system and accessibility. Templates plus a picture give each lab its own look in minutes.
- **Created by the super-admin in the console.** The lab knows its own words. A working default page at creation meets "when the lab joins".

## Consequences
- Anyone can reach a lab and its sign-in from one address.
- One more public endpoint pair (`/v1/labs/{slug}/landing`, `/background`). Both expose only public branding and cache for a day by version.
- Tests: `tenants/tests/test_landing.py`, `features/lab-landing/components/lab-landing.test.tsx`, `features/lab-settings/components/landing-editor.test.tsx`, and `e2e/lab-staff.spec.ts` (the Manager edits it; a visitor opens it and reaches sign-in). Every browser test now expects `/home` after sign-in.
