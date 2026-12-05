# 038 — Verify and release, and send back

**Date:** 2026-12-05 · **Status:** Accepted

## Context
FLOWS §5:
- a verification queue for a Chief Scientist's sections, STAT first;
- open the sample to see results, flags, previous results and entry notes;
- verify and release (own entries included), or send back to the bench with a comment.

ROLES.md: only Chief Scientists verify; their name is recorded as the accountable verifier; Lab Scientists never verify. Release also triggers the PDF and messages, which are Stage 9.

## Decision
- **Queue** (`GET /v1/samples/verification?section=`): the section's `resulted` samples, STAT first, then the earliest due.
  - Same page design as the worklist ("N to verify"), live over the same channels (decision 036).
  - A partial index (migration 0016) holds exactly those samples in that order.
- **Review** shows the entry sheet read-only, plus:
  - who entered the values, and when;
  - **the patient's previous released value** for each parameter (latest one, same section), with its flag and date.
- **Verify and release** (`POST /v1/results/sample/{id}/verify`):
  - Chief Scientists of the section only (`ChiefOnly`, then a section check); **their own entries included**.
  - Every test run must be `entered`.
  - Each test run records `verified_by`, `verified_at` and `released_at`; the database checks that release comes after verification. The sample becomes `released`.
  - The audit entry names the tests, their versions and any criticals.
  - One step for now: we have no separate "verified but not yet released" state to wait in.
- **Send back** (`POST …/send-back`):
  - a comment is required (3–500 characters);
  - the sample returns to `in_progress`;
  - the note shows on the worklist row ("Sent back") and on the entry page.
  - The values stay. The scientist corrects them (new versions) or confirms them, and saves; **saving unchanged after a send-back still returns it to verification**.
- **After release**, entry is closed ("Changes go through an amendment"). Amendments with a reason are the next slice.
- **Who can see:** the review page is open to the section's scientists (read-only); only Chief Scientists see the buttons.

## Alternatives considered
- **Verify per test instead of per sample:** the bench and the report work per sample. Per-test release would split one tube's report.
- **Refusing self-verification:** ROLES.md allows it for small labs where one Chief Scientist covers a section, and records the name so it stays accountable.
- **Previous results from all sections:** only the same section's tests compare meaningfully.

## Consequences
- Stage 9 hangs the PDF and messages on `result.released` via the outbox.
- The next slice adds **amend after release**: a reason, a new version, and the report marked "Amended".
