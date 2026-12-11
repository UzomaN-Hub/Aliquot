# 057: Microbiology, part 2: the workbench, saved as versions

**Date:** 2026-12-11 · **Status:** Accepted

## Context
A culture isn't a row of numbers entered once. Day one brings macroscopy, microscopy, a Gram stain, and plates set up. The plates are read the next day or later; organisms and sensitivities follow (Stage 13). Several scientists may touch the same culture across those days. CLAUDE.md: results are versioned, never updated in place.

## Decision
- **One `micro_reports` row per test per sample** (migration 0028): where the work stands (`status`, `stage`) and which version is current.
- **Every save is a new `micro_versions` row holding the whole worksheet** (JSON checked by `MicroWork`): macroscopy, wet-prep microscopy, Gram stain findings, culture (result, media, hours incubated, note) and a comment.
  - The app role may only INSERT and SELECT versions. The database refuses any edit or delete, as it does for chemistry results (decision 037).
- **Why the whole worksheet and not a table per finding.** A worksheet is read and verified as a whole, and the next stage adds to it without restructuring tables. "What did the bench know on Tuesday?" is just that version. Stage 13 adds isolates and S/I/R to the same worksheet.
- **Nobody overwrites a colleague's reading unseen** (optimistic concurrency). A save carries the version that was on screen (`expected_version`). If someone saved since, it's refused with "Reload to see their work first", and nothing is lost.
- **Stage** follows the work: *Microscopy* until the culture result is set, then *Culture read*. Identification and sensitivity arrive with Stage 13.
- **Who and when:**
  - The section's own scientists, Lab and Chief, record work while the sample is received, in progress, or waiting for verification.
  - The first save moves the sample to *in progress*.
  - **Send for verification** is allowed once every test on the sample has been saved with its culture read, and moves it to *resulted*.
  - Verification, preliminary and final reports are Stage 14.
- **The worklist sends Microbiology samples to the workbench** (`/samples/<id>/micro`). The value grid already refuses them (decision 056).
- Typed text is kept as typed while editing and trimmed only when saved. Trimming on every keystroke swallowed the space in "20-25 /HPF"; the screen test caught it.

## Alternatives considered
- **Edit one row in place with an updated-at stamp.** It loses what the bench knew before each change and breaks the versioning rule.
- **Separate relational tables for findings now.** More joins and migrations for every new field. Reporting across cultures (the lab statement, Stage 15) can read the JSON, or a view can be added when it's needed.
- **Lock the sample while someone has it open.** Locks get left behind when a tab closes. The version check costs nothing until two people really collide.

## Consequences
- Microbiology has a working bench from reception to "sent for verification".
- Tests: `micro/tests/test_workbench.py` (version 1, then 2; a stale save refused; verification waits for the culture; section-only; the worksheet checked; versions can't be updated), `features/micro/components/workbench.test.tsx`, and `e2e/lab-micro.spec.ts` (day one, day two, sent for verification).
