# 039 — Amending released results

**Date:** 2026-12-05 · **Status:** Accepted

## Context
FLOWS §5.5: "Amend after release: reason required, new version created, patient and doctor notified 'Amended result'." ROLES.md: only Chief Scientists amend, with a reason. CLAUDE.md: results are never updated in place; amendments add a version with a reason.

## Decision
- **Who:** a Chief Scientist of the sample's section (`ChiefOnly` plus the section check), and only on a **released** sample. Before release, corrections stay at the bench (decision 037).
- **How:** `POST /v1/results/sample/{id}/amend` takes the corrected values and a **reason (3–500 characters)**.
  - Entry and amendment share one code path (`_apply`): rounding, range, flag and calculated values are worked out exactly as at entry.
  - Each **changed** value (and any calculated value that follows from it) becomes a new version **carrying the reason**. The released value stays on record, not current.
  - Unchanged values keep their version. An amendment that changes nothing is refused.
  - The test run becomes `amended`; the sample stays `released`.
- **What people see:** the review shows each new value with **"was 6.5"** beside it, the reasons, an "Amended after release" note, and an **Amend results** link for Chief Scientists. Later samples compare against the amended value.
- **Audit:** `result.amended` with the reason, the new values and flags, and **what each replaced**.
- **Messages:** the "Amended result" notice to patient and doctor rides on the outbox in Stage 9–10. The report marks the result amended from `test_runs.status`.

## Alternatives considered
- **Re-opening a released sample for normal entry:** loses the line between "corrected at the bench" and "changed after the doctor may have seen it". Amendments must be visible as amendments.
- **One reason per value:** one change usually has one cause; a single reason, kept on every changed row, is enough and quicker at the bench.
- **Requiring re-verification after amending:** the amending Chief Scientist is already the accountable verifier. A second approval step can be added per lab later if asked for.

## Consequences
- With this, Stage 8's flows are complete, and so is **Milestone 1: chemical pathology end to end**.
- Stage 9 (delivery) builds the report: amended results are labelled, and the patient and doctor are notified.
