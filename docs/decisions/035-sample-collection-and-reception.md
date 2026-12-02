# 035 — Sample collection, reception and rejection

**Date:** 2026-12-02 · **Status:** Accepted

## Context
Stage 6 starts the bench. FLOWS §3.5 says Front Desk marks a sample collected. FLOWS §4.1 says the section scans it, then receives it or rejects it with a reason, and a rejection asks Front Desk to recollect "as a new sample on the same request". ROLES.md gives collection to Front Desk, and reception to Lab and Chief Scientists of the sample's own section.

## Decision
- **One transition table** (`samples.service.SAMPLE_ACTIONS`), the same pattern as a lab's life (decision 034):

  | Action | Who | From | To |
  | --- | --- | --- | --- |
  | collect | Front Desk | awaiting collection | collected |
  | receive | the section's scientists | collected | received |
  | reject | the section's scientists | collected or received | rejected |

  A refused step says why in plain words ("Front Desk hasn't marked this sample collected yet.").
- **Collect** works only once the request is paid or pay later, the same rule as labels. The time defaults to now. The API also accepts a stated time within the last two days, for tubes marked late.
- **Receive needs collect first.** We could have let reception skip it, but then the collection time would be missing or guessed, and it matters (glucose falls in a tube left sitting). The bench is told to ask Front Desk.
- **Receive starts the turnaround clock:** `due_at` = received + the longest TAT among the tube's tests.
- **Reject** takes one of: haemolysed, clotted, insufficient, wrong container, unlabelled, or other (a note is required for "other"). It immediately creates the **recollection**:
  - same container and tests, the section's next number (CP1 rejected → CP2);
  - `recollection_of_id` points back to the rejected sample;
  - it starts "awaiting collection", and Front Desk prints its label.
  - The request page shows both containers; labels skip rejected ones.
- **Section check:** a scientist acts only on samples of their own sections (from the signed token). Others see "belongs to *Section*. Pass it to that bench."
- **Every step** writes the sample's own timeline (`sample_events`) and the audit log, in the same transaction, and accepts `Idempotency-Key`.
- **The database checks** that who and when travel together, and that a rejected sample has who, when and a known reason (migration 0013).
- **Reception page** (PAGES 19): one barcode field. A USB scanner types the code and presses Enter. After Receive or Reject, the field clears and keeps focus for the next tube, and a "This session" list shows what was done.

## Alternatives considered
- **Reject only before receiving:** haemolysis is often seen only after spinning. Allowing rejection from received matches the bench.
- **Reusing the rejected sample's barcode:** two tubes would share one barcode, and the audit trail would blur. A new barcode is clearer.
- **Camera scanning now:** USB scanners act as keyboards and need no code. Camera scanning (@zxing/browser, STACK.md) comes with the worklist slice, loaded only when opened.

## Consequences
- Front Desk isn't notified of a rejection yet. They see it on the request. Messages come with the outbox (Stage 9/10).
- Next slice: the section worklist (STAT first, then due time), live over SSE.
