# 056: Microbiology, part 1: the lab's organisms, antibiotics, panels and tests

**Date:** 2026-12-11 · **Status:** Accepted

## Context
Stage 12 starts Medical Microbiology. SCOPE.md:
- staged results over days (microscopy and Gram stain, culture, organism ID, antibiotic sensitivity S/I/R);
- preliminary and final reports;
- **configurable organism and antibiotic lists per lab**.

Before the bench can record a culture, the lab needs its tests and its own lists. PAGES 31 ("Organisms and antibiotics") is the Manager's page for those lists.

## Decision
- **A `micro` module** owns everything microbiology. This first part holds the lists; the workbench, isolates and reports follow in it.
- **Three lab-owned lists** (migration 0027), each with forced RLS, composite tenant-safe keys and narrow grants:
  - `organisms`: name, Gram reaction (`pos`, `neg`, `n/a`);
  - `antibiotics`: name, class;
  - `antibiotic_panels` with `antibiotic_panel_items`: the antibiotics tested together against one isolate, **in bench order**.
  - Names are unique per lab, ignoring case.
  - Nothing is deleted. A retired entry (`active = false`) stays on reports that named it, and reports will copy names, not just ids.
  - Only panel membership rows are replaced on edit. That's configuration, not a clinical record.
- **Defaults are a starting point**, like reference ranges (decision 028):
  - 26 common clinical organisms, 30 antibiotics in their classes, and 4 panels (Urine Gram-negative, Gram-negative, Pseudomonas, Gram-positive).
  - A lab copies them once with **Load the default lists** (safe to repeat), then owns them. Which agents a lab tests, and how it reads them, follows its own standard (CLSI or EUCAST).
- **Who:** the Manager adds, renames, retires and builds panels. Chief Scientists and Lab Scientists read the lists (they need them at the bench). Front Desk doesn't see them. Every change is audited in plain sentences (decision 052).
- **Default microbiology tests** in the catalogue, with no result fields: Urine, Stool, Wound swab, High vaginal swab and Sputum M/C/S, Throat swab C/S, and Blood culture (7-day turnaround). They come with five specimens and their containers, named by what they are.
- **The value grid refuses microbiology samples** (`micro_workbench`, 409). A culture is staged work over days, not a row of numbers; it gets its own workbench in the next part.
- **A structural safety test** (`tenants/tests/test_isolation.py`):
  - every table with a `lab_id` has RLS enabled **and forced**, with a policy;
  - the app role has no rights on audit-log partitions, which are reached only through their parent.
  - It covers tables added later too.

## Alternatives considered
- **Organisms and antibiotics as catalogue tests or parameters.** They aren't things a patient is billed for, and they need their own fields (Gram, class) and panels.
- **Hard-coded lists.** SCOPE.md says per lab, and Uzoma's rule for ranges applies: defaults, never hard-coded.
- **Loading the lists with the catalogue's "Copy the default tests".** The catalogue would have to call microbiology, which will itself need the catalogue (a circular dependency). So the lists page has its own button, and the demo seed loads both.

## Consequences
- A lab with Microbiology on can request M/C/S tests. Their samples (`…-MB1`) reach the microbiology worklist; results are recorded once the workbench lands (Stage 12, part 2).
- Labs that copied the defaults before this change don't get the new tests from the catalogue page, whose button only shows when the catalogue is empty. The Manager adds them, or the demo seed tops them up. A "new defaults available" prompt can come later.
- Tests: `micro/tests/test_lists.py`, `features/micro/components/micro-lists.test.tsx`, `e2e/lab-catalogue.spec.ts` (load the lists, see E. coli and a panel), and the RLS structure tests.
