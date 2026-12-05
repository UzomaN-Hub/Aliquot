# 037 — Result entry: versions, ranges, flags and calculated values

**Date:** 2026-12-05 · **Status:** Accepted

## Context
Stage 7's gate: "Results entered and flagged correctly." The CLAUDE.md rules:
- results are versioned, never updated in place;
- units and ranges are snapshotted at the time of use;
- flags always show their letters.

Decision 028 left Stage 7 to choose a patient's range by sex and age, and to say "no reference range" rather than guess.

## Decision
- **Tables (migration 0015):** `test_runs` (one per test on a sample) and `results` (one row per parameter per version).
  - Saving again adds a version; the old row stays, marked not current.
  - **The app's database role may update only `is_current`** (a column-level grant). A stored value, unit, range or flag can't be edited by a bug or by hand-written SQL, and a test proves it.
- **Copied onto each result:** parameter code and name, unit, low/high and critical limits, and a note when no range applied.
- **The server is the authority.** It rounds (half up, to the parameter's decimals), picks the range, flags and calculates. The browser repeats the same rules only to show flags as you type, and both sides are tested against the same hand-worked cases.
- **Range choice:** by sex and **age on the day of collection, in the lab's timezone**. Age bands run up to, not including, their upper limit; the catalogue refuses overlaps, so at most one range applies. **No range → no flag**, and the screen says "No range for this age".
- **Flags:**
  - at or beyond a critical limit → **CL/CH**;
  - beyond a normal limit → **L/H** (exactly on a normal limit is normal);
  - otherwise **N**.
  - Text and choice values aren't flagged.
- **Calculated values** (fixed formulas, inputs from the same test only):
  - anion gap = Na − (Cl + HCO₃);
  - eGFR = CKD-EPI 2021 from the *stored, rounded* creatinine, adults only;
  - LDL = Friedewald, **not calculated above TG 4.5 mmol/L** ("measure LDL directly").
  - A calculated value whose inputs change is recalculated. If it can no longer be calculated, the old value stops being current, so a stale value never stays on the report.
- **Status:**
  - a test run is `entered` once all its typed values are in;
  - the sample is `in_progress` while values are missing and `resulted` once every test is entered;
  - a resulted sample leaves the worklist for verification (Stage 8).
  - Corrections before verification are new versions; after it, amendments with a reason (Stage 8).
- **Criticals:** shown as you type, flagged CH/CL, and listed in the audit entry. **Automatic doctor alerts don't exist yet (Stage 10)**, so the screen says "Critical. Phone the requesting doctor now, and note who you told." It will switch to DESIGN.md's wording when alerts are built.
- **Who:** the sample's own section's Lab and Chief Scientists. Saves accept `Idempotency-Key` and write the audit log (values and flags) in the same transaction.

## Alternatives considered
- **Flags computed only in the browser:** a tampered or buggy client could store a wrong flag. The server decides.
- **Updating a result row on correction:** loses what was first entered and when. Versions keep it.
- **Free-text formulas:** unsafe to evaluate, impossible to test (decision 028).
- **The DESIGN.md critical wording now:** it promises an automatic alert that doesn't exist yet. Telling the scientist to phone is the safe truth until Stage 10.

## Consequences
- Stage 8 builds the verification queue on `test_runs.status = 'entered'` (its index exists).
- Haematology (Stage 11) reuses these tables with its own grid; Microbiology has its own (SCHEMA §7).
