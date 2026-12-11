# 054: Home for the bench and the Manager

**Date:** 2026-12-11 · **Status:** Accepted

## Context
Decision 053 gave Front Desk a working Home. Uzoma asked for the other roles' Home pages too. Scientists and Chief Scientists open the app wanting to know how much is waiting in their sections; the Manager wants to know how the day is going.

## Decision
- **Scientists and Chief Scientists** see each of their own sections:
  - *Waiting at the bench* (received or in progress), *Overdue* (waiting and past its due time), and *STAT*.
  - Chief Scientists also see *To verify*. Lab Scientists never verify (ROLES.md), so the API doesn't send them that figure.
  - Each section links to its worklist, and for Chief Scientists to verification.
- **The Manager** sees *Today so far*, from midnight in the lab's own timezone: requests made, samples received, results released, samples rejected, and money taken. Below it come the front desk lists from 053.
- A person with two roles sees both parts.
- **Figures** are a new pattern in the styleguide: the number in mono with what it counts in words. A count needing action now (overdue) turns Eosin, and its name already says why (never colour alone).
- `GET /v1/home/bench` and `GET /v1/home/today` sit in the read-only `home` module and use the samples and requests services.
- **Migration 0025**:
  - `sample_events_status_at_idx` on (lab, status, time) answers "how many reached this status since midnight", and the 3-day released list too. It replaces 0024's narrower `sample_events_released_idx`.
  - `requests_paid_at_idx` covers money taken.
  - The bench counts use the existing worklist and verification indexes, whose partial conditions hold exactly those samples.
  - Every query takes under 1 ms on the demo data. The demo tables are too small to show which index Postgres picks at scale; Stage 16's million-sample seed will confirm the plans.

## Alternatives considered
- **Charts (samples per hour, turnaround trends).** Useful later. The TAT dashboard is out of v1 scope (SCOPE.md). Plain counts answer "what needs me now".
- **Counting from `samples` timestamps** (`received_at`, …). A sample has one `received_at`, but releases, amendments and rejections are events. Sample events are the one record of what happened when.

## Consequences
- Home is now useful for every role. Each part refreshes every minute.
- Tests: `home/tests/test_bench_and_today.py`, `features/home/components/home.test.tsx`, and `e2e/lab-request.spec.ts` (the Chief Scientist reaches verification from Home).
