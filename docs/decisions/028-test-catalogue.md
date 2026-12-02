# 028 — The test catalogue: defaults, adult-only ranges, retired not deleted

**Date:** 2026-12-02 · **Status:** Accepted (reference values pending Uzoma's review)

## Context
Stage 4's gate is "Manager configures the lab". FLOWS §2.4: the catalogue "starts from Aliquot's default catalogue; Manager edits prices, ranges, critical limits, turnaround times". The catalogue decides the flags on patient results, so a wrong default range is a patient-safety problem, not a cosmetic one.

## Decision
- **Tables (migration 0008):** `specimen_types`, `tests`, `parameters`, `reference_ranges`, all lab-owned (RLS forced, composite FKs).
  - A test's section must be one the lab has (FK to `lab_sections`).
  - Prices are integer kobo, never negative, and **null until the lab sets one**.
- **Nothing is deleted.** Tests are switched off (`active`). A new set of ranges **retires** the old rows (`retired_at`, `retired_by`); no table has a DELETE grant.
  - Results will copy their unit and ranges when entered (Stage 7). History is safe twice over.
- **Range rules, in the service and again in the database:**
  - low ≤ high;
  - critical low < low, and critical high > high;
  - at least one limit per row;
  - an age band ends after it starts.
  - The service also refuses **overlaps**: two rows that could apply to the same patient (same or "any" sex, overlapping ages), because the flag would be ambiguous.
- **Defaults** live in code (`app/modules/catalogue/defaults.py`) and are reviewed in PRs.
  - Chemical Pathology for now: E/U/Cr, LFT, Lipid profile, FBS, RBS, Uric acid.
  - SI units.
  - Sex-specific ranges where they differ.
  - Critical limits for Na, K, HCO₃ and glucose.
  - Calculated anion gap, eGFR (CKD-EPI 2021) and LDL (Friedewald).
- **Adults only (18 years and over).** Defaults never apply adult limits to children, where they would mislead (creatinine, ALP). A child with no matching range gets no automatic flag, and Stage 7 says so on screen. Labs add paediatric bands in the editor.
- **Loading is the Manager's choice**, from the empty catalogue page. It's safe to repeat: tests the lab already has (by code) are never touched.
- **Calculated values** name a fixed formula (`anion_gap`, `egfr_ckd_epi_2021`, `ldl_friedewald`, checked by the database). Never free-text formulas.
- **Reading:** anyone signed in (front desk needs prices, scientists need units). **Changing:** Manager only, idempotent, audited with before and after.
- **Deferred:** `panel_items` (tests made of tests) until a test needs it. E/U/Cr, LFT and lipids are single tests with several parameters. Haematology and Microbiology defaults come in their stages; organisms and antibiotics come with Microbiology.

## Alternatives considered
- **Copy defaults automatically when a lab is created:** the console would have to write a lab's catalogue (decision 015 keeps it out of lab data), and labs that don't want defaults would have to clean up.
- **Ranges for all ages from day one:** adult numbers would silently flag children wrongly.
- **Delete-and-reinsert ranges:** loses the record of what range was in force when.
- **Free-text formulas:** unsafe to evaluate, impossible to test.

## Consequences
- The default numbers need a qualified reviewer (Uzoma) before any real lab uses them. The file says "Reviewed by: pending".
- Stage 7 picks the patient's range by sex and age in days, and must say "no reference range for this age" rather than guess.
