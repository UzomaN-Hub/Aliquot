# 052: Audit details in plain English; a key for result flags

**Date:** 2026-12-10 · **Status:** Accepted

## Context
In the first full test (Stark Labs) Uzoma found two things that assume a technical reader:
- The audit log's **Details** showed the stored record as JSON (`{"status": "received", "due_at": "2026-12-10T06:29:23+00:00"}`). Managers and Chief Scientists aren't programmers.
- He had to guess what **CH** and **CL** mean on result screens. The printed report explained the flags; the screens didn't.

## Decision
- **The server writes the details as sentences** (`apps/api/app/modules/audit/describe.py`), and the API sends only those (`AuditItem.details: list[str]`), not the raw `before`/`after`.
  - A change reads "Label: old → new". Money is naira from kobo, times are in the lab's timezone, and codes become words.
  - Results, payments, reference ranges, links and reports have sentences of their own.
  - Ids, storage names and fingerprints are never shown. They stay in the stored record.
  - A Chief Scientist gets only what was done, never what it replaced (ROLES.md, unchanged).
- **A flag key** (`FlagKey` in `components/ui/flag.tsx`) sits once under the results on the entry and review screens: "H high · L low · CH critical high · CL critical low · ABN abnormal". Each flag also says its meaning on hover. The report already carries the same line.

## Alternatives considered
- **Render the JSON nicely in the browser.** It still shows field names and ids, and the browser would have to know every action's shape. The server already knows the lab's timezone and the money rules.
- **Store sentences in the audit table.** The record must stay data, so wording can improve later without rewriting history, which the database forbids anyway.
- **Keep the raw data in the API beside the sentences.** Nothing reads it today, and sending less is safer. An export (Stage 15) can add it back for the Manager.

## Consequences
- Every new audited field needs a label in `FIELD_LABELS`. Without one it still reads as words, never as code.
- Tests: `audit/tests/test_describe.py` (sentences), `test_audit_screen.py` (no raw data, Chief Scientists see no "before"), `e2e/lab-staff.spec.ts` (Details reads "Reason: Left the lab").
