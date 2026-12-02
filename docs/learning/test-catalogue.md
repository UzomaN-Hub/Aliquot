# The test catalogue

**Decision 028.** The catalogue is configuration with clinical consequences: the reference ranges here decide whether a result gets an H, L, CH or CL flag. So it's built so mistakes are hard to make and history is never lost.

## The four tables (SCHEMA.md §3)
| Table | Holds | Example |
| --- | --- | --- |
| `specimen_types` | What's collected, in what container | Serum, plain or gel tube |
| `tests` | What the lab offers, its price and turnaround | E/U/Cr, ₦…, 4 h |
| `parameters` | Each value a test reports, with unit and decimals | Potassium, mmol/L, 1 dp |
| `reference_ranges` | Normal and critical limits per sex and age band | Any sex, 18 y+, 3.5–5.1, CL < 2.8, CH > 6.2 |

## Ideas worth knowing
- **Snapshots protect history.** When a result is entered (Stage 7) it copies the unit and range in force. Editing the catalogue later never changes a reported result.
- **Retire, don't delete.** Saving new ranges marks the old rows `retired_at` / `retired_by`. You can always answer "what range did we use in March?". No catalogue table has a DELETE grant.
- **Rules in two places.** The service gives friendly messages ("A critical low must be below the normal low limit"). The database has CHECK constraints, so even a bug or a hand-written SQL statement can't store a nonsense range.
- **No overlaps.** Two rows that could both apply to one patient (same or "any" sex, overlapping ages) are refused, because the flag would depend on which row the code happened to pick.
- **Adults only by default.** Adult creatinine or ALP limits flag healthy children as abnormal. Until a lab adds paediatric rows, children get no automatic flag, and Stage 7 says so.
- **Money in kobo, typed in naira.** `nairaToKobo` reads what people type as text ("2,500.50" → 250050), never through floating point, where 0.29 × 100 = 28.999….
- **Named formulas only.** Calculated values (anion gap, eGFR CKD-EPI 2021, Friedewald LDL) name one of three tested formulas, checked by the database. No free-text formulas.

## Where
- API: `apps/api/app/modules/catalogue/` (defaults in `defaults.py`), migration `20261202_0008_catalogue.py`.
- Web: `apps/web/src/features/catalogue/`, `src/lib/format/money.ts`, `src/lib/format/catalogue.ts`.
- Tests: `test_catalogue_api.py` (20, including a guard that every default range is valid), `catalogue.test.tsx`, `money-and-catalogue.test.ts`, `e2e/lab-catalogue.spec.ts`.
