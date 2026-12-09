# 050: A worker on staging, and a one-click demo lab

**Date:** 2026-12-09 · **Status:** Accepted

## Context
Uzoma's first full test must check everything built so far, including delivery (PDF reports) and critical-alert escalation. Both need the background worker, which staging didn't have; COSTS.md plans a paid Render worker at Stage 15. He also asked for a fresh demo lab ("Stark Labs") with fictional logins, without database addresses or console steps on his side.

## Decision
- **Staging runs the worker inside the API container.**
  - `apps/api/start.sh` starts Celery (worker plus Beat, one process, `--pool=solo`) beside the API, only when `ENVIRONMENT=staging` and Redis is configured.
  - Both share `/tmp/aliquot-storage` for PDFs, which is wiped on each deploy; that's fine for test data.
  - It's free: same instance, nothing to set up.
  - Production starts only the API and runs the worker as its own service (Stage 15). It also refuses local storage (decision 046).
- **The "Demo lab on staging" workflow** (`.github/workflows/demo-lab.yml`) is started by hand from the Actions tab.
  - It runs `demo_seed --staging --create` with the staging owner URL the deploy already uses.
  - It creates the lab if missing, turns on all three sections, and adds 8 fictional staff (Manager; a Chief Scientist and a Lab Scientist per section; Front Desk), priced tests and 10 patients in every state.
  - It sets alert escalation to 5 minutes, so escalation can be watched quickly.
- **The staff password** comes from the `DEMO_PASSWORD` repository secret, which GitHub masks in logs. Without it the workflow refuses to run, rather than print a password into a public log.

## Alternatives considered
- **Pay for the Render worker now:** the right setup for production, but a cost before the first pilot. The same image runs both ways.
- **Run the seed from Uzoma's laptop with the owner URL:** works (decision 049), but it's the "hard stuff" he asked to avoid.
- **Fixed demo passwords in the repository:** the repository is public, so anyone could sign in to the staging demo lab.

## Consequences
- On the free plan, staging sleeps after 15 minutes without traffic, and so does the worker. Escalation resumes when staging wakes.
- PDFs made on staging disappear on the next deploy. Opening one then shows "can't be opened right now"; re-releasing or amending makes a new one.
