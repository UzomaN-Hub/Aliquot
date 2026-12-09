# 049: Demo data for full tests

**Date:** 2026-12-09 · **Status:** Accepted

## Context
Uzoma tests on staging at checkpoints, about every three stages, in Tavnit Labs filled with demo data, rather than setting up a lab by hand each time. The first checkpoint is after Stage 11. He also needs a believable lab to pitch from.

## Decision
- **`app.scripts.demo_seed`** fills an existing, active lab with fictional data. It runs locally, or against staging with `--staging --lab <address>`, where it asks for the staging **owner** URL with a hidden prompt (like `create_platform_admin`). It runs on Uzoma's own computer, never in CI.
- **Staff:**
  - It creates or resets the seven fictional Tavnit staff with **one fresh random password, printed once**. No password is written in this public repo; staging is on the internet.
  - Their two-step sign-in is cleared, so Managers and Chief Scientists set it up again on first sign-in. The staff and sections step runs as the database owner, because the app's own role can't create staff, and rightly so.
- **The data goes through the app's own services:**
  - defaults loaded, prices set, containers renamed by what they contain;
  - two doctors;
  - ten patients, one per state:
    - awaiting payment;
    - paid and waiting to be collected;
    - collected and waiting at reception;
    - on the chemistry and haematology worklists;
    - waiting for verification, with critical glucose and Hb alerts;
    - released;
    - released then amended (6.5 → 6.3, both critical, so the first alert is withdrawn and a new one opens);
    - rejected (haemolysed) with a recollection tube.
  - Every row is exactly what the app would make: audit entries, outbox events and alerts included.
- **Safe to run again:** passwords are reset, and a patient's scenario is skipped if that patient already exists, so a run that stopped halfway resumes.
- **Fictional everything:** names, `.example` emails, 234800000xxxx phone numbers, results.

## Alternatives considered
- **SQL inserts of finished rows:** fast, but they skip the rules (flags, versions, alerts, audit), so the demo would show data the app could never produce.
- **Drive the HTTP API:** realistic, but Managers and Chief Scientists need two-step codes, which a script can't type without storing secrets.

## Consequences
- The staging test needs the worker for PDFs, which staging doesn't have yet (Stage 15). Released samples show "Making the report" there.
- The same script can build the permanent demo lab for pitching (Stage 17).
