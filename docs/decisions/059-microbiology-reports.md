# 059: Microbiology, part 4: preliminary, final and amended reports

**Date:** 2026-12-11 · **Status:** Accepted

## Context
FLOWS §4: "The Chief Scientist can release a **preliminary report** (e.g. Gram stain, 'Culture in progress, final in 48 h') to the doctor … The final report replaces it and locks the result." SCOPE.md: preliminary and final reports; final release locks the report. Stage 14 also needs the microbiology PDF. Chemistry and haematology reports already go through the outbox and a worker (decisions 040 and 041).

## Decision
- **Four actions for a Chief Scientist of the section** (ChiefOnly, then a section check), each audited in plain words:
  - **Send a preliminary report** while the sample is on the bench, once every test has some saved work. It may be sent again as work moves on (Gram stain on day one, organism on day two); each makes a new PDF. The sample stays on the bench.
  - **Verify and release**, once the bench has sent it for verification and every check from decision 058 still holds. Own work included: they're named as the verifier. The sample is released, the final PDF follows, and the work is **locked**: saving is refused.
  - **Send back** to the bench with a note (like chemistry, decision 038).
  - **Amend** a released report: a new version carrying its **reason**, the same checks as release, and an *amended* report that prints the reason. Never an edit.
- **Who and when** for the preliminary and the final release are kept on `micro_reports` (migration 0029: `preliminary_at/by`, `verified_at/by`, `released_at`, with checks that a time always has its person and release follows verification). The work itself stays in its versions.
- **One worker, two report bodies:**
  - `make_report` sees a Microbiology sample and builds its PDF from the versioned worksheet (`micro.report_data`, `micro_report_context`).
  - New outbox event `micro.preliminary`, alongside `results.released` and `results.amended`.
  - A preliminary job that only runs after the final release **makes nothing**, so a "preliminary" PDF can never sit on top of a final one (tested).
- **Templates share one base.** `report.html` (chemistry and haematology) and the new `micro_report.html` both extend `_base.html`: letterhead, patient and sample facts, signatories, and the preliminary and amended notices. The chemistry report renders byte-for-byte as before (checked final and amended, apart from one shared style rule).
- **On paper:**
  - macroscopy; microscopy as label and value (only what was recorded); Gram stain lines ("Many Gram-negative bacilli in clusters"); and culture ("No growth after 48 hours of incubation", "Culture in progress");
  - each organism with its growth and colony count, then its antibiotics with **S/I/R** (R also in Eosin), zone and, if any, MIC;
  - the comment, amendment reasons, and "S sensitive · I intermediate · R resistant".
  - Signed "Work recorded by", plus "Preliminary report sent by" or "Verified and released by".
- **The workbench is where a Chief Scientist reviews Microbiology.** The verification queue links there. While a sample waits for verification, **Verify and release** is the one main button and saving becomes secondary. Released reports appear in a Reports panel.

## Alternatives considered
- **A separate review page as in chemistry.** The workbench already shows every reading in place, and a Chief Scientist may correct a reading before releasing it.
- **Preliminary as a sample status.** The sample isn't finished; only a report went out. Keeping it on the report row leaves the bench flow unchanged.
- **Patient links for preliminary reports now.** Links still go out for released samples only. FLOWS has the preliminary going to the doctor, which arrives with messaging (Stage 10's remainder).

## Consequences
- Microbiology is complete from request to final report: **Milestone 2 (all three sections work)**, pending Uzoma's test.
- Tests: `micro/tests/test_reports.py` (preliminary PDF, final locks the work, amendment with its reason and an amended PDF, send back, a late preliminary job makes nothing), `features/micro/components/workbench-chief.test.tsx`, and `e2e/lab-micro.spec.ts` (the Chief Scientist releases from the verification queue). Chemistry reports were checked unchanged by the template split.
