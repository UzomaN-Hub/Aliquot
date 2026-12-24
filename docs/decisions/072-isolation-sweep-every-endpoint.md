# 072: Every endpoint swept for another lab's and another section's ids

**Date:** 2026-12-24 · **Status:** Accepted

## Context
TESTING.md §11: "every ID-based endpoint tested with another lab's and another section's IDs." Isolation was tested module by module (patients, requests, staff, catalogue…), but nothing proved that *every* endpoint does it. And nothing would stop a new endpoint from skipping it.

## Decision
`tenants/tests/test_every_endpoint_isolation.py`:
- **The list comes from the API itself** (its OpenAPI document): 14 kinds of id across 45+ endpoints. Public lab pages by slug, the console and token-based patient links are excluded; each has its own tests.
- **Lab A** gets real records through the API: catalogue, a patient, a paid request, a released sample, microbiology lists. A report, a statement and a critical alert are inserted directly, because a worker makes those.
- **Control first:** someone inside Lab A with every role must find every record, never a 404. This proves the ids are real.
- **Lab B** (every role, every section) calls every endpoint with Lab A's ids:
  - reads must answer 403 or 404;
  - writes must never succeed and never crash (403/404/409/422). Key writes get plausible bodies so they reach the lookup.
  - **Afterwards Lab A is unchanged** (patients, requests, samples, runs, results, prices, staff, alerts, links) and has no new audit entries.
- **A new endpoint with an id the test doesn't know fails the test.**
- **Another section, same lab:** a Haematology scientist and a Haematology Chief can't save values on, verify, send back, reject, or (once released) amend a Chemical Pathology sample. They use real values, so only the section rule can stop them.

## What it found
`GET /v1/requests/for-patient/{id}` answered **200 with an empty list** for another lab's patient. No data leaked (row security hid the rows), and the same answer came for any made-up id, so it revealed nothing. But it was the only endpoint not saying "not found". It now answers 404 for a patient outside the lab, like the rest. The sweep was shown to fail with the old behaviour.

## Alternatives considered
- **A hand-written list of endpoints.** It would go stale, and new endpoints would slip past.
- **Testing reads only.** Writes are where an attacker changes records; the "unchanged afterwards" check covers them.

## Consequences
- Every new id-based endpoint needs its id added to the test's map, which makes isolation part of building it.
- Writes Lab B sends with an empty body may stop at validation. The unchanged-records check still covers them, and the main writes use real bodies.
