# 066: Portfolio first, on free tiers

**Date:** 2026-12-19 · **Status:** Accepted

## Context
Stage 17 planned a paid production deploy with a custom domain, and Stage 18 a demo video and launch posts. Running production (always-on API and worker, a production database, file storage, a domain) has a monthly cost the project can't carry yet.

## Decision
- Aliquot ships v1 as a **flagship portfolio project**, fully built and tested, running on **free tiers**: the web app on its `*.vercel.app` address, staging as the public showcase with the fictional demo labs.
- **Free services still get set up:** Sentry (error tracking, decision 063) and Cloudflare R2 (file storage, decision 041).
- **The legal documents** in `docs/legal/` are adopted as drafted.
- **Dropped for now:** paid production deploy, custom domain, demo video, launch posts.
- **Unchanged:** the quality bar, every test gate in TESTING.md that runs on CI, and security. Nothing is cut because it's "only a portfolio".

## Alternatives considered
- **Pay for production now.** Not affordable yet.
- **Stop at staging without finishing Stages 16–18.** That would leave performance and security unproven, and no manual or case study.

## Consequences
- BUILD_PLAN Stage 17 becomes "Showcase" (free-tier staging with demo labs); Stage 18 keeps the README, case study and user manual.
- The free Render instance sleeps when idle, so the first visit after a quiet spell is slow. The README says so.
- **To resume a real launch later:**
  - a paid API and worker;
  - a production database;
  - a domain;
  - a legal review;
  - the release-gate tests that need a production-like environment (soak, chaos, backup-restore drill, ZAP on a live target).
