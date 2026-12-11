# 058: Microbiology, part 3: organisms and sensitivities

**Date:** 2026-12-11 · **Status:** Accepted

## Context
Stage 13: after the plates are read, the bench identifies what grew, then tests each organism against a set of antibiotics and reads each as **S** (sensitive), **I** (intermediate) or **R** (resistant). SCHEMA.md sketched `micro_isolates` and `micro_susceptibilities` tables. Decision 057 keeps the whole worksheet per version.

## Decision
- **Isolates live inside the versioned worksheet** (`MicroWork.isolates`), not in separate tables, so they're versioned and never edited like the rest of the work (decision 057). No migration.
  - Each isolate has the organism (from the lab's list), its growth (scanty, light, moderate, heavy), a colony count as the bench writes it (e.g. `>10^5 CFU/mL`), the panel it was tested with, and its sensitivities.
  - Each sensitivity has the antibiotic (from the lab's list), its result (S, I, R, or not read yet), and an optional zone (mm) or MIC. At most 4 isolates and 40 antibiotics each.
- **The server copies names from the lab's own lists on every save.** It also checks the organism and antibiotics belong to the lab, and never trusts names sent by the browser. A report therefore says what the lab's list said when the work was saved, even if the list is renamed or the entry retired later.
- **Panels fill in antibiotics in bench order.** Any reading already made for an antibiotic is kept. Single antibiotics can be added or removed.
- **Checked when saved:** organisms only when the culture grew (growth or mixed growth), and no antibiotic twice on one organism.
- **Checked before verification:**
  - a culture reported as *growth* has at least one organism;
  - every antibiotic listed has been read or removed.
  - *Mixed growth* may go without an organism ("likely contamination; please repeat").
- **Stage** follows the furthest step recorded: *Organism identified*, then *Sensitivities read*.
- On screen the letters always show; R is also Eosin, never colour alone (DESIGN.md).

## Alternatives considered
- **`micro_isolates` and `micro_susceptibilities` tables now.** They'd need their own versioning to keep the never-edit rule, and every save would touch three tables. Cross-culture questions (an antibiogram, the lab statement) can read the JSON, or a database view can be added when needed. SCHEMA.md is updated to match.
- **Trusting the names the browser sends.** One tampered request could put any organism name on a report.

## Consequences
- Microbiology now runs from reception to a culture with organisms and sensitivities, ready for verification. Preliminary and final reports are Stage 14.
- Tests: `micro/tests/test_sensitivity.py` (names copied by the server, only the lab's own entries, nothing twice, no organism without growth, verification waits for the organism and every antibiotic, mixed growth without an organism), `features/micro/components/isolates.test.tsx`, and `e2e/lab-micro.spec.ts` (E. coli, the urine panel, all 10 read).
