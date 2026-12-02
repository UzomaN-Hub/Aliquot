# 032 — Labs add their own tests

**Date:** 2026-12-02 · **Status:** Accepted (extends decision 028)

## Context
After Stage 4 the catalogue showed only Chemical Pathology, the only section with Aliquot defaults so far. Uzoma reminded us that labs must be able to build their own catalogue. Every lab runs tests Aliquot will never ship by default, and Haematology and Microbiology defaults only arrive with their stages (11–14).

## Decision
- A **Manager adds a test** in any section the lab has switched on: section, code (stored in capitals, unique in the lab), name, specimen (an existing type or a new one), turnaround, an optional price, and at least one result field.
- **Result fields** are a number (unit, 0–4 decimals, reference ranges), free text (no range or flag), or one of a list of answers (e.g. blood group). Choice fields need at least two different answers; units and decimals belong to numbers only.
- A Manager can **add a result field** to any test, including a default one (e.g. LDH on the LFT).
- **New specimen types** get a code from their name (`Whole blood` → `WHOLE_BLOOD`, with a number added if taken).
- Ranges are set afterwards in the existing editor, so the same rules (no overlaps, criticals outside normal, retire not delete) cover every test, default or not.
- Same guarantees as decision 028: audited (`catalogue.test_added`, `catalogue.parameter_added`), idempotent, Manager only, no deletes. A test needs a price before front desk can request it.

## Alternatives considered
- **Wait for the section stages to ship defaults:** labs couldn't use Aliquot for the tests they actually run.
- **Free-form "anything goes" result fields:** flags need numbers and ranges, and lists need fixed answers to report cleanly. Three clear types cover chem path, haematology counts and categorical results (blood group, genotype).

## Consequences
- Generic result entry (Stage 7) must handle all three types. Specialised screens (FBC grid, microbiology stages) come with their own stages and may offer richer defaults.
- Removing a result field isn't offered: results may already depend on it. Hiding one can come later, as a status rather than a delete.
