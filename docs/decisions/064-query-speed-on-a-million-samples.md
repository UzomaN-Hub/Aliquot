# 064: Query speed checked on a million samples, in CI

**Date:** 2026-12-15 · **Status:** Accepted

## Context
TESTING.md §9: every screen's queries on the full dataset (1,000,000 samples, 5,000,000 results, 20 labs) must use an index and finish in under 50 ms. With a few hundred rows every query is fast, so a missing index only shows up once a lab has years of data. Uzoma asked for heavy tests to run on GitHub's machines, not his laptop.

## Decision
- **`perf_seed.py`** fills the dataset in SQL (`generate_series`), one statement per table per lab, so it takes minutes.
  - Each lab gets one staff member with every role, an E/U/Cr test with 6 fields, patients, and requests spread over three years.
  - Samples come in a fixed mix: 90% released, 4% on the bench, 3% awaiting verification, 2% rejected, 1% to collect.
  - Released and resulted samples get their results; samples also get their events and audit entries.
  - It refuses staging and production, only creates `perf-NN` labs, and skips any lab that already exists.
- **`perf_explain.py`** calls **the real API**, the same 28 requests the screens make, as a perf-01 user.
  - A SQLAlchemy `after_cursor_execute` hook runs `EXPLAIN (ANALYZE, FORMAT JSON)` on each SELECT right after it runs, on the same connection and in the same transaction. The lab setting and row security are therefore exactly the screen's.
  - A query **fails** at 50 ms or more, or on a **Seq Scan of a table over 100,000 rows**. Small tables are rightly read whole.
  - We proved it can fail: with the limits shrunk, it flagged 27 of 28 screens and named the table and query each time.
- **`performance.yml`** runs both on GitHub's runner:
  - on PRs that touch migrations, repositories or the perf scripts;
  - nightly;
  - by hand.
  - The table appears on the run's summary page.

## What it found on the first full-size run (fixed in migration 0032)
| Screen | Before | After | Cause |
|---|---|---|---|
| Bench Home | 69.4 ms, whole samples table read | 1.1 ms | The counts ask for three statuses; each existing partial index held only some. New `samples_open_idx` holds exactly those, with the counted columns included. |
| Scan a barcode | whole samples table read | 0.1 ms | "Was it recollected?" filters on `recollection_of_id`, which had no index. New partial `samples_recollection_idx`. |

Both were invisible with a few hundred samples. Patient search by name is the slowest remaining query (34 ms with 10,000 patients in one lab); it's within budget, and we're watching it.

## Alternatives considered
- **Hand-written copies of each query, explained in a script.** These drift from the code; a new query would never be checked.
- **`auto_explain` in Postgres.** It needs server settings and logs to parse, and can't tell which screen a query came from.
- **Running it on every PR.** Seeding takes several minutes, and most PRs don't change queries.
- **Locally.** Possible (`--samples 20000` for a quick try), but the million rows belong on CI.

## Consequences
- Not covered: the live-updates stream (k6 will load-test it), the console (a few hundred labs at most), and what runs inside the lookup functions (seen as one step). Microbiology screens need micro samples in the seed (later).
- Numbers from the first full run go into `docs/performance.md`.
- Learning note: `docs/learning/query-plans.md`.
