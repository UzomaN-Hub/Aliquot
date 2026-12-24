# 071: Fields that line up, sections that stand out

**Date:** 2026-12-24 · **Status:** Accepted

## Context
Uzoma's staging review (raised for the second time):
- **Side-by-side fields don't line up.** In Lab settings, "Phone" has a hint and "Email" doesn't, so the Email box sits higher. A `FieldRow` built on CSS subgrid was added on 2 Dec (#36) to fix exactly this, but forms written since went back to plain grids.
- **Section headings are easy to scroll past.** Section headings were 16 px, barely bigger than the fields around them. Page titles came in two sizes (36 px on 24 pages, 20 px on 24 others), so on the smaller pages sections hardly stood apart.

Also from the same review:
- the logo limit (300 KB) was too small;
- a storage failure on upload showed only "something went wrong".

## Decision
- **Every row of side-by-side fields is a `FieldRow`.** Each `Field` has three parts (label and hint · control · error), and a row shares those three grid rows (subgrid), so a hint, an error or a wrapping label on one field never moves its neighbour's box. Seven rows were converted: Lab settings, the landing editor, the micro workbench, statements. The workbench's list of microscopy fields became one row per pair.
- **A browser test guards it** (`e2e/forms-alignment.spec.ts`). On every form a Manager can open, any two controls sharing a line must start within 1 px of each other, and the failure names both fields. A future form that skips `FieldRow` fails CI.
- **One heading hierarchy:**
  - page titles 36 px on every management page;
  - section headings 20 px semibold, through a shared `PageSection` with a hairline rule and space above;
  - "On this page" text links on long pages (Lab settings).
  - The bench working screens (result entry, review, micro workbench, labels, report viewer) keep their compact titles, so data gets the room; error screens are unchanged.
  - Instrument Serif stays off app screens (DESIGN.md: landing and sign-in only).
- **Upload limits:** logo 1 MB (was 300 KB), background 4 MB (was 3 MB). Both are still rebuilt and shrunk (decision 068). 4 MB rather than 5 because uploads pass through the web host, whose documented request limits are 4–4.5 MB.
- **Storage failure on upload:** 503 `upload_unavailable`, "The picture couldn't be saved right now. Try again in a moment.", logged as an error so it reaches Sentry.

## Alternatives considered
- **Hints below the control** would align most rows, but errors and wrapping labels would still misalign them, and decision 020 put hints above for a reason.
- **Fixing only Lab settings** would let the same thing come back on the next form; hence the test.
- **Serif section headings** are against DESIGN.md's rule for app screens.

## Consequences
- `PageSection` and `OnThisPage` are in `/styleguide` with a light and dark specimen (`ThemePair` can now give each copy its own ids).
- New long pages use `PageSection`; new side-by-side fields use `FieldRow`; the alignment test enforces the latter.
