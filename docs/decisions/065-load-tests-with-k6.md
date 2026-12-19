# 065: Load tests with k6, on GitHub's runner

**Date:** 2026-12-15 · **Status:** Accepted

## Context
TESTING.md §9 asks for load (200 staff for 30 min), stress, spike, soak and a login storm before each release. Uzoma approved k6 as long as heavy runs happen in CI, not on his laptop. Two things make a realistic test awkward:
- Chief Scientists and Managers always use two-step sign-in.
- Refresh tokens rotate on every use, and reusing an old one revokes the session (theft detection).

## Decision
- **`load_sessions.py`** gives every perf lab 6 Lab Scientists, 2 Chief Scientists and 2 Front Desk staff (200 across 20 labs), each with a live session. The file of refresh tokens goes to k6.
  - k6 swaps each token through the real `/refresh`, so no authenticator codes are needed.
  - With `--copies N` each staff member is signed in on N "devices": one session per virtual user, so rotation never clashes.
  - It refuses staging and production, and the file exists only on the throwaway runner.
- **`load/day.js`** is a working day, one virtual user per staff member, with pauses to think:
  - bench: Home → worklist → entry sheet → save values;
  - chief: verification queue → verify and release;
  - front desk: Home → search → patient → their requests.
  - A 409 (a colleague got there first) is the API protecting the record, not an error.
  - Profiles: `load` (p95 < 200 ms, failures < 0.1%), `soak`, `stress` (records the breaking point, doesn't fail), `spike` (only the "recovery" window, 2 minutes after the spike, must be healthy), and `smoke` (5 staff, 1 minute: checks the scripts).
- **`load/login_storm.js`**: 10,000 sign-ins in 60 s, half with the wrong password, while 40 colleagues keep working.
  - Only 200, 401 and 429 are allowed answers.
  - Colleagues must stay under 1% failures and 1 s p95.
  - `load_storm_check.py` then confirms the database holds exactly one session per successful sign-in.
- **`load.yml`** runs by hand only (Actions → Load tests), choosing the profile. It seeds the million-sample dataset, starts the API **as one process, as on Render**, runs k6, and puts the numbers on the run's summary page.
  - `ENVIRONMENT=local`, because under `test` every request opens a new database connection.
  - Redis is on, as in production.

## Alternatives considered
- **Signing in through two-step for chiefs inside k6.** It needs TOTP maths in k6, and it tests sign-in again in every iteration. Sign-in gets its own storm test instead.
- **Running on every PR.** 20 minutes to over 4 hours per run; TESTING.md puts these before each release.
- **Against staging.** The free Render instance sleeps and has 512 MB, so we'd be measuring the free plan. CI gives a clean, repeatable machine. A staging run can come once there's a paid plan.
- **Locally.** Only the `smoke` profile, through Docker (`grafana/k6`), to check the scripts.

## Consequences
- k6, the API and Postgres share one 4-core runner, so the numbers are conservative. A breaking point found here is a floor, not a ceiling.
- No worker runs during the test, so released results queue in the outbox. The worker's throughput is its own test (TESTING.md: "Worker throughput").
- **Not yet:** 1,000 open live-update (SSE) connections. k6 needs an extension to read a stream; that comes next.
- Results go into `docs/performance.md`. Learning note: `docs/learning/load-testing.md`.
