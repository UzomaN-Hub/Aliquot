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

## Load: 200 staff for 30 minutes (decision 065)
**Run:** 19 Dec 2026, Actions → Load tests → `load`, on the full dataset above. One API process (as on Render), Redis on, k6 on the same 4-core runner.
- **Staff:** 6 Lab Scientists, 2 Chief Scientists and 2 Front Desk per lab, across 20 labs.
- **Work:** entering results, verifying and releasing, searching and opening patients, with pauses to think.

| Measure | Result | Budget |
|---|---|---|
| Requests | 89,242 (44.7 a second) | |
| Failed | 0.001% (1 request) | < 0.1% |
| Median | 36 ms | |
| p95 | **132 ms** | < 200 ms |
| p99 | 218 ms | |
| Slowest | 484 ms | |

## Login storm: 10,000 sign-ins in 60 seconds (decisions 065, 067)
**First run, 19 Dec 2026: failed.** 2,643 attempts timed out after 30 s, only 174 got a clean 429, and colleagues' screens stalled. Argon2 was running on the event loop with no limit on waiting checks. Fixed in decision 067.

**After the fix, 19 Dec 2026: passed.** Same storm, 100,000-sample dataset, 40 signed-in colleagues working throughout.

| Measure | Before (067) | After |
|---|---|---|
| Attempts that hung or crashed | 2,643 | **0** |
| Clean 429 refusals | 174 | **9,064** |
| Signed in | 342 | 452 |
| Slowest answer | 55.7 s | **2.9 s** (refusals come within the 2 s wait) |
| Colleagues | stalled | p95 < 1 s, no failures |
| Sessions in the database vs. successful sign-ins | – | **452 = 452**: no partial sessions |

**Scaling plan:** one API process served about 7.5 sign-ins a second on a shared 4-core runner (452 in 60 s, while also serving colleagues). 10,000 sign-ins in a minute (about 167 a second) would need roughly 20–25 such processes. A real lab never needs that; the rate limits and load shedding are the defence when an attacker tries.

## Page speed and size (decision 074)
**Run:** 26 Dec 2026, CI runner (Chromium), under Lighthouse's throttling: 150 ms latency, 1.6 Mbit/s down, 750 kbit/s up, CPU 4× slower, cache off.

| Page | JS (compressed) | LCP | CLS |
|---|---|---|---|
| Landing | 168 KB | 1.24 s | 0.008 |
| Lab's public page | 223 KB | 0.77 s | 0 |
| Sign-in | 219 KB | 2.41 s (first paint) | 0 |
| Home (bench) | 257 KB | 2.86 s | 0 |
| Worklist | 257 KB | 2.82 s | 0 |

About 155 KB of every page is the framework itself (React DOM 70 KB, Next.js runtime 45 KB, shared pieces). Budgets are these numbers plus ~10%, enforced on every web pull request.

## Still to record
Load, stress, spike, login storm, soak and live updates (k6); worker throughput; Lighthouse; bundle sizes.
