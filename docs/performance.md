# Performance results

The numbers behind TESTING.md §9. Each section says where its numbers came from; CI reruns the query check nightly (Actions → Performance).

## Query speed on the full dataset (decision 064)
**Dataset:** 20 labs, 1,000,000 samples, 5,580,000 results, 1,890,000 sample events and as many audit entries, 200,000 patients. Seeded in 17.5 minutes on GitHub's runner (Postgres 17, default settings).
**Budget:** every query under 50 ms; no Seq Scan on a table over 100,000 rows.
**Run:** 15 Dec 2026, PR #87. All 28 screens within budget.

| Screen | Queries | Slowest (ms) |
|---|---|---|
| Home: front desk | 11 | 3.3 |
| Home: bench | 4 | 1.0 |
| Home: Manager's today | 7 | 2.4 |
| Patients: recent | 4 | 2.4 |
| Patients: search by name | 4 | 21.2 |
| Patients: search by phone | 4 | 6.1 |
| Patient | 4 | 0.1 |
| Patient's requests | 19 | 0.2 |
| Request | 7 | 0.2 |
| Request labels | 7 | 0.2 |
| Worklist | 8 | 2.7 |
| Verification queue | 7 | 2.3 |
| Scan a barcode | 8 | 0.1 |
| Result entry sheet | 18 | 0.5 |
| Sample's reports | 7 | 0.1 |
| Critical alerts | 5 | 0.1 |
| Audit log | 7 | 0.9 |
| Audit log: one sample | 8 | 0.8 |
| Audit log: samples area | 7 | 1.0 |
| Statements | 4 | 0.1 |
| Tests | 4 | 0.5 |
| Test | 14 | 0.1 |
| Specimens | 4 | 0.1 |
| Staff | 6 | 0.1 |
| Staff member | 7 | 0.1 |
| Lab settings | 4 | 0.1 |
| Signed-in user | 6 | 0.1 |
| Lab landing (public) | 1 | 0.1 |

**Fixed along the way (migration 0032):** bench Home went from 69.4 ms (a whole-table read) to 1.0 ms; the barcode scan's whole-table read became 0.1 ms.
**Watching:** patient search by name (21.2 ms with 10,000 patients in one lab) is the slowest query; trigram search grows with the patient list.

## Still to record
Load, stress, spike, login storm, soak and live updates (k6); worker throughput; Lighthouse; bundle sizes.
