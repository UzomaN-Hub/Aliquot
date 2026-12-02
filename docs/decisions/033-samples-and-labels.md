# 033 — Samples, containers and barcode labels

**Date:** 2026-12-02 · **Status:** Accepted

## Context
FLOWS §3.4: "System generates lab no. and one barcode label per container; shows which containers to collect." Labels only print after payment (or pay later). The bench (Stage 6) will scan these barcodes to receive samples, so the barcode must be unique, scannable and free of patient data.

## Decision
- **Containers:** a request's tests are grouped by **section and specimen type**. FBS and RBS share one fluoride tube; E/U/Cr gets a plain tube; each section gets its own tube even for the same specimen, because each bench receives its own.
- **Tables (migration 0011):**
  - `samples` (status starts `awaiting_collection`);
  - `sample_tests` (which tests are in which container);
  - `sample_events` (every status change, append-only: the future timeline and turnaround clock).
  - All lab-owned, with RLS forced and composite FKs.
- **Barcode:** `<lab no.>-<section><n>`, e.g. `261202-0001-CP1` (CP, HM, MB), unique per lab, checked by the database. It's printed as **Code 128** (python-barcode, STACK.md), as SVG, and contains no patient data.
- **Copied onto the sample:** the specimen name and container, so labels and the bench always show what was actually collected.
- **Labels** (`GET /v1/requests/{id}/labels`):
  - patient name, sex and age, lab number, date, STAT, container, tests and barcode;
  - patient details only in the response body;
  - refused with `409 not_paid` until the request is paid or pay later;
  - printing is recorded (`request.labels_printed`, Front Desk).
- **Print layout:** each label is drawn at 50 × 25 mm. Printing hides the app shell and puts one label on each 50 × 25 mm page (`@page`), so label printers print a strip.
- **Older requests** (made before this slice) get their containers the first time they're opened, from their tests' current specimens.

## Alternatives considered
- **One label per test:** wastes labels and tubes. Labs collect per tube, not per test.
- **One label per request:** each bench needs its own tube to receive and scan.
- **Patient name or number in the barcode:** anyone with a scanner could read it. The code links to the record only through the system.
- **Generating barcodes in the browser:** would need a new JavaScript library. python-barcode is already in STACK.md, and the server is the one source of truth.

## Consequences
- Stage 6 builds on `samples` and `sample_events`: collection, reception (scan), rejection with reasons, the live worklist.
- Label sizes other than 50 × 25 mm may need a lab setting later.
