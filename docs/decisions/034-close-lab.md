# 034 — Closing a lab (archive) and reopening it

**Date:** 2026-12-02 · **Status:** Accepted

## Context
The console could only **suspend** a lab, which is meant to be temporary (an unpaid bill, say). Uzoma suspended the staging Tavnit Labs, then tried to create it again and hit "address already used". He asked for a way to retire a lab properly, with an undo.

Clinical records must be kept for years, so nothing can be deleted. A lab's address also appears in old patient result links and on printed reports, so it can't be handed to someone else.

## Decision
- **A third status, `closed`** (migration 0012), with `closed_at`. A database CHECK keeps `closed_at` set exactly when the lab is closed.
- **The lab's life is a small, explicit table** (`tenants.service.LAB_ACTIONS`):

  | Action | From | To |
  | --- | --- | --- |
  | suspend | active | suspended |
  | reactivate | suspended | active |
  | close | active or suspended | closed |
  | reopen | closed | active |

- **Closing:**
  - asks for a reason (audit log);
  - asks for the lab's **address typed out**, so a lab is never closed by a slip of the mouse;
  - is recorded as `platform.lab_closed` (and reopening as `platform.lab_reopened`).
- **A closed lab:**
  - staff can't sign in, and open sessions end on their next request (the same live check as suspension, decision 025);
  - its sign-in page says "*Lab* has closed";
  - the console keeps it as a **read-only archive**: no edits, no suspend or reactivate, only **Reopen**;
  - the labs list shows it apart, under "Closed labs".
- **Addresses are never reused,** even after closing. The slug stays on the lab row, so the existing unique constraint already enforces this; the "address taken" message now says so. **Names aren't unique**, so a new lab may use the same name with a new address.
- **Reopen** is the undo. The lab becomes active at its old address, with every record where it was.

## Alternatives considered
- **Hard delete:** breaks record retention and every old link, and can't be undone. Not in v1.
- **Freeing the address on close:** a new lab could then receive an old lab's patient links. Rejected for safety.
- **Only suspend, with a note:** doesn't separate "unpaid this month" from "gone", and the list fills up with old labs.

## Consequences
- Postgres can't remove an enum value, so the 0012 downgrade keeps `closed` in the type (unused) and turns closed labs into suspended ones.
- Still to come: exporting a closed lab's records for hand-over (with the data export feature), and patient links showing "closed" once patient links exist (Stage 8).
